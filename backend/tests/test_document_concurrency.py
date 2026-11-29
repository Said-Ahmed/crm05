from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from queue import Queue
import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile, Headers
from app.core.exceptions import DomainError
from app.modules.clients.models import Client
from app.modules.deals.models import Deal
from app.modules.deals.schemas import DealUpdate
from app.modules.deals.service import update_deal, archive_deal
from app.modules.documents.models import Document
from app.modules.documents.schemas import DocumentUpload
from app.modules.documents.service import upload_document
from app.modules.documents.storage import LocalStorage
from app.modules.users.models import User
from test_deal_concurrency import committed_deal_data, new_deal, wait_for_block
from test_document_storage import pdf_bytes


@pytest.fixture
def committed_documents(db_engine, committed_deal_data):
    ids = committed_deal_data
    with Session(db_engine) as db:
        deal = new_deal(ids)
        db.add(deal)
        other = Client(
            client_type="company", display_name="Other", created_by=ids["actor"]
        )
        db.add(other)
        db.flush()
        ids = {**ids, "deal": deal.id, "other": other.id}
        db.commit()
    try:
        yield ids
    finally:
        with Session(db_engine) as db:
            db.execute(delete(Document).where(Document.uploaded_by == ids["actor"]))
            # Drop the deal first if the test moved it to the additional client.
            db.execute(delete(Deal).where(Deal.id == ids["deal"]))
            db.execute(delete(Client).where(Client.id == ids["other"]))
            db.commit()


def upload(db, ids, storage):
    file = UploadFile(
        BytesIO(pdf_bytes()),
        filename="a.pdf",
        headers=Headers({"content-type": "application/pdf"}),
    )
    return upload_document(
        db,
        DocumentUpload(
            document_type="contract",
            title="A",
            deal_id=ids["deal"],
            client_id=ids["client"],
        ),
        file,
        db.get(User, ids["actor"]),
        storage,
        10485760,
    )


@pytest.mark.parametrize(
    "operation,expected",
    [("change_client", "DOCUMENT_CLIENT_MISMATCH"), ("archive", "DEAL_ARCHIVED")],
)
def test_context_change_commits_before_upload(
    db_engine, committed_documents, tmp_path, operation, expected
):
    ids = committed_documents
    pids = Queue()
    storage = LocalStorage(tmp_path / "objects")

    def uploading():
        with Session(db_engine) as db:
            pids.put(db.scalar(text("SELECT pg_backend_pid()")))
            try:
                upload(db, ids, storage)
            except DomainError as exc:
                return exc.code
            return "unexpected success"

    with db_engine.connect() as connection, ThreadPoolExecutor(max_workers=1) as pool:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
            actor = db.get(User, ids["actor"])
            if operation == "archive":
                archive_deal(db, ids["deal"], actor)
            else:
                update_deal(db, ids["deal"], DealUpdate(client_id=ids["other"]), actor)
        future = pool.submit(uploading)
        try:
            wait_for_block(db_engine, pids.get(timeout=5))
        finally:
            transaction.commit()
        assert future.result(timeout=20) == expected
    assert not list(storage.root.iterdir())


def test_upload_commits_before_client_change(db_engine, committed_documents, tmp_path):
    ids = committed_documents
    pids = Queue()
    storage = LocalStorage(tmp_path / "objects")

    def changing():
        with Session(db_engine) as db:
            pids.put(db.scalar(text("SELECT pg_backend_pid()")))
            try:
                update_deal(
                    db,
                    ids["deal"],
                    DealUpdate(client_id=ids["other"]),
                    db.get(User, ids["actor"]),
                )
            except DomainError as exc:
                return exc.code
            return "unexpected success"

    with db_engine.connect() as connection, ThreadPoolExecutor(max_workers=1) as pool:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
            upload(db, ids, storage)
        future = pool.submit(changing)
        try:
            wait_for_block(db_engine, pids.get(timeout=5))
        finally:
            transaction.commit()
        assert future.result(timeout=20) == "DOCUMENT_CLIENT_MISMATCH"
    with Session(db_engine) as db:
        assert db.get(Deal, ids["deal"]).client_id == ids["client"]
        assert db.scalar(select(Document.id).where(Document.deal_id == ids["deal"]))
