from concurrent.futures import ThreadPoolExecutor
from queue import Queue
import pytest
from sqlalchemy import delete, select, text, func
from sqlalchemy.orm import Session
from app.core.exceptions import DomainError
from app.modules.contracts.models import Contract
from app.modules.contracts.schemas import ContractCreate
from app.modules.contracts.service import create_contract
from app.modules.documents.service import archive_document
from app.modules.documents.storage import LocalStorage
from app.modules.users.models import User
from test_document_concurrency import committed_documents, upload
from test_deal_concurrency import committed_deal_data, wait_for_block


@pytest.fixture
def context(db_engine, committed_documents, tmp_path):
    ids = committed_documents
    with Session(db_engine) as db:
        document = upload(db, ids, LocalStorage(tmp_path / "objects"))
    try:
        yield {**ids, "document": document["id"]}
    finally:
        with Session(db_engine) as db:
            db.execute(delete(Contract).where(Contract.document_id == document["id"]))
            db.commit()


def create(db, ids):
    return create_contract(
        db,
        ContractCreate(
            document_id=ids["document"], client_id=ids["client"], deal_id=ids["deal"]
        ),
        db.get(User, ids["actor"]),
    )


@pytest.mark.parametrize("first", ["create", "archive"])
def test_serialized_create_vs_duplicate_and_document_archive(db_engine, context, first):
    ids = context
    pids = Queue()

    def worker():
        with Session(db_engine) as db:
            db.execute(text("SET LOCAL statement_timeout = '15s'"))
            pids.put(db.scalar(text("SELECT pg_backend_pid()")))
            try:
                create(db, ids)
            except DomainError as exc:
                return exc.code
            return "unexpected success"

    with db_engine.connect() as connection, ThreadPoolExecutor(max_workers=1) as pool:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
            if first == "create":
                create(db, ids)
            else:
                archive_document(db, ids["document"], db.get(User, ids["actor"]))
        future = pool.submit(worker)
        try:
            wait_for_block(db_engine, pids.get(timeout=5))
        finally:
            transaction.commit()
        assert future.result(timeout=20) == (
            "CONTRACT_EXISTS" if first == "create" else "DOCUMENT_ARCHIVED"
        )
    with Session(db_engine) as db:
        assert db.scalar(
            select(func.count())
            .select_from(Contract)
            .where(Contract.document_id == ids["document"])
        ) == (1 if first == "create" else 0)
