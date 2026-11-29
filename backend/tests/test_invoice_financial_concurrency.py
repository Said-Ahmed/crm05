from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from queue import Queue
import pytest
from sqlalchemy import select, delete, func, text, update
from sqlalchemy.orm import Session
from app.core.exceptions import DomainError
from app.modules.invoices import workflow
from app.modules.invoices.models import Invoice, InvoiceItem, InvoiceSequence
from app.modules.settings.models import CompanySettings
from app.modules.settings.schemas import CompanyResponse
from app.modules.documents.models import Document
from app.modules.users.models import User
from app.modules.audit.models import AuditLog
from app.modules.documents.storage import LocalStorage
from test_invoice_concurrency import linked_context
from test_contract_concurrency import context
from test_document_concurrency import committed_documents
from test_deal_concurrency import committed_deal_data, wait_for_block


@pytest.fixture
def financial(db_engine, linked_context, tmp_path):
    ids = linked_context
    storage = LocalStorage(tmp_path / "files")
    with Session(db_engine) as db:
        settings = db.get(CompanySettings, 1)
        old = CompanyResponse.model_validate(settings).model_dump(exclude={"id"})
        settings.company_name = "Concurrency company"
        settings.timezone = "Europe/Moscow"
        settings.invoice_prefix = "RACE"
        invoice = db.get(Invoice, ids["invoice"])
        invoice.items = [
            InvoiceItem(
                description="Item",
                quantity=Decimal("1"),
                unit_price=Decimal("10.00"),
                line_total=Decimal("10.00"),
            )
        ]
        invoice.total = Decimal("10.00")
        db.commit()
    try:
        yield ids, storage
    finally:
        with Session(db_engine) as db:
            db.execute(delete(Document).where(Document.invoice_id == ids["invoice"]))
            db.execute(delete(InvoiceSequence).where(InvoiceSequence.prefix == "RACE"))
            db.execute(
                update(CompanySettings).where(CompanySettings.id == 1).values(**old)
            )
            db.commit()


def test_two_issues_return_one_number_pdf_and_transition_audit(db_engine, financial):
    ids, storage = financial
    pids = Queue()

    def worker():
        with Session(db_engine) as db:
            db.execute(text("SET LOCAL statement_timeout='15s'"))
            pids.put(db.scalar(text("SELECT pg_backend_pid()")))
            return workflow.issue(
                db, ids["invoice"], db.get(User, ids["actor"]), storage
            )

    with db_engine.connect() as connection, ThreadPoolExecutor(max_workers=1) as pool:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
            first = workflow.issue(
                db, ids["invoice"], db.get(User, ids["actor"]), storage
            )
        future = pool.submit(worker)
        try:
            wait_for_block(db_engine, pids.get(timeout=5))
        finally:
            transaction.commit()
        assert future.result(timeout=20)["invoice_number"] == first["invoice_number"]
    with Session(db_engine) as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(Document)
                .where(Document.invoice_id == ids["invoice"])
            )
            == 1
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(
                    AuditLog.entity_id == ids["invoice"],
                    AuditLog.action == "invoice.issued",
                )
            )
            == 1
        )
    assert len(list(storage.root.iterdir())) == 1


@pytest.mark.parametrize("first", ["mark-paid", "cancel"])
def test_payment_and_cancellation_race_has_only_one_valid_transition(
    db_engine, financial, first
):
    ids, storage = financial
    pids = Queue()
    with Session(db_engine) as db:
        workflow.issue(db, ids["invoice"], db.get(User, ids["actor"]), storage)
    second = "cancel" if first == "mark-paid" else "mark-paid"

    def worker():
        with Session(db_engine) as db:
            db.execute(text("SET LOCAL statement_timeout='15s'"))
            pids.put(db.scalar(text("SELECT pg_backend_pid()")))
            try:
                workflow.transition(
                    db,
                    ids["invoice"],
                    db.get(User, ids["actor"]),
                    second,
                    "Reason" if second == "cancel" else None,
                )
            except DomainError as exc:
                return exc.code
            return "unexpected success"

    with db_engine.connect() as connection, ThreadPoolExecutor(max_workers=1) as pool:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
            workflow.transition(
                db,
                ids["invoice"],
                db.get(User, ids["actor"]),
                first,
                "Reason" if first == "cancel" else None,
            )
        future = pool.submit(worker)
        try:
            wait_for_block(db_engine, pids.get(timeout=5))
        finally:
            transaction.commit()
        assert future.result(timeout=20) == "INVOICE_STATE_CONFLICT"
    with Session(db_engine) as db:
        assert db.get(Invoice, ids["invoice"]).status == (
            "paid" if first == "mark-paid" else "cancelled"
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(
                    AuditLog.entity_id == ids["invoice"],
                    AuditLog.action.in_(["invoice.paid", "invoice.cancelled"]),
                )
            )
            == 1
        )
