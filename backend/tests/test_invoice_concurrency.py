from concurrent.futures import ThreadPoolExecutor
from queue import Queue
import pytest
from sqlalchemy import select, func, delete, text
from sqlalchemy.orm import Session
from app.core.exceptions import DomainError
from app.modules.users.models import User
from app.modules.invoices.models import Invoice, InvoiceItem
from app.modules.invoices.schemas import InvoiceCreate, InvoiceUpdate
from app.modules.invoices.service import create_invoice, update_invoice
from app.modules.contracts.models import ContractInvoiceLink
from app.modules.contracts.link_service import change_link
from test_contract_concurrency import context
from test_document_concurrency import committed_documents
from test_deal_concurrency import committed_deal_data, wait_for_block
from app.modules.contracts.service import create_contract
from app.modules.contracts.schemas import ContractCreate


@pytest.fixture
def linked_context(db_engine, context):
    ids = context
    with Session(db_engine) as db:
        actor = db.get(User, ids["actor"])
        contract = create_contract(
            db,
            ContractCreate(
                document_id=ids["document"],
                client_id=ids["client"],
                deal_id=ids["deal"],
            ),
            actor,
        )
        invoice = create_invoice(db, InvoiceCreate(client_id=ids["client"]), actor)
    try:
        yield {**ids, "contract": contract["id"], "invoice": invoice["id"]}
    finally:
        with Session(db_engine) as db:
            db.execute(
                delete(ContractInvoiceLink).where(
                    ContractInvoiceLink.invoice_id == invoice["id"]
                )
            )
            db.execute(
                delete(InvoiceItem).where(InvoiceItem.invoice_id == invoice["id"])
            )
            db.execute(delete(Invoice).where(Invoice.id == invoice["id"]))
            db.commit()


@pytest.mark.parametrize("first", ["link", "client"])
def test_link_and_client_change_preserve_compatibility(
    db_engine, linked_context, first
):
    ids = linked_context
    pids = Queue()

    def operation(db, kind):
        actor = db.get(User, ids["actor"])
        if kind == "link":
            return change_link(db, ids["contract"], ids["invoice"], actor)
        return update_invoice(
            db, ids["invoice"], InvoiceUpdate(client_id=ids["other"]), actor
        )

    def worker():
        with Session(db_engine) as db:
            db.execute(text("SET LOCAL statement_timeout = '15s'"))
            pids.put(db.scalar(text("SELECT pg_backend_pid()")))
            try:
                operation(db, "client" if first == "link" else "link")
            except DomainError as exc:
                return exc.code
            return "unexpected success"

    with db_engine.connect() as connection, ThreadPoolExecutor(max_workers=1) as pool:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
            operation(db, first)
        future = pool.submit(worker)
        try:
            wait_for_block(db_engine, pids.get(timeout=5))
        finally:
            transaction.commit()
        assert future.result(timeout=20) == "CONTRACT_CLIENT_MISMATCH"
    with Session(db_engine) as db:
        count = db.scalar(
            select(func.count())
            .select_from(ContractInvoiceLink)
            .where(ContractInvoiceLink.invoice_id == ids["invoice"])
        )
        assert count == (1 if first == "link" else 0)


def test_concurrent_same_link_is_idempotent(db_engine, linked_context):
    ids = linked_context
    pids = Queue()

    def worker():
        with Session(db_engine) as db:
            pids.put(db.scalar(text("SELECT pg_backend_pid()")))
            result = change_link(
                db, ids["contract"], ids["invoice"], db.get(User, ids["actor"])
            )
            return result["id"] if isinstance(result, dict) else result.id

    with db_engine.connect() as connection, ThreadPoolExecutor(max_workers=1) as pool:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
            created = change_link(
                db, ids["contract"], ids["invoice"], db.get(User, ids["actor"])
            )
        future = pool.submit(worker)
        try:
            wait_for_block(db_engine, pids.get(timeout=5))
        finally:
            transaction.commit()
        assert str(future.result(timeout=20)) == str(created["id"])
    with Session(db_engine) as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(ContractInvoiceLink)
                .where(ContractInvoiceLink.invoice_id == ids["invoice"])
            )
            == 1
        )
