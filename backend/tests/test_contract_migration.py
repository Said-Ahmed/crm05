import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
import pytest
from sqlalchemy import text, select
from sqlalchemy.exc import IntegrityError
from app.modules.contracts.models import Contract
from app.modules.documents.models import Document


def test_contract_upgrade_preserves_document(db_engine):
    def migrate(*args):
        subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=Path(__file__).parents[1],
            env=dict(os.environ, DATABASE_URL=os.environ["CRM_TEST_DATABASE_URL"]),
            check=True,
        )

    migrate("downgrade", "0008")
    actor, client, document = uuid4(), uuid4(), uuid4()
    try:
        with db_engine.begin() as db:
            db.execute(
                text(
                    "INSERT INTO users(id,email,password_hash,full_name,role) VALUES(:id,:email,'test-only','Contracts migration','admin')"
                ),
                dict(id=actor, email=f"{actor}@example.com"),
            )
            db.execute(
                text(
                    "INSERT INTO clients(id,client_type,display_name,created_by) VALUES(:id,'company','Existing',:actor)"
                ),
                dict(id=client, actor=actor),
            )
            db.execute(
                text(
                    "INSERT INTO documents(id,document_type,title,original_filename,storage_key,content_type,size_bytes,client_id,uploaded_by) VALUES(:id,'contract','Existing','a.pdf',:key,'application/pdf',1,:client,:actor)"
                ),
                dict(id=document, key=str(document), client=client, actor=actor),
            )
            before = db.execute(
                text("SELECT * FROM documents WHERE id=:id"), dict(id=document)
            ).one()
        migrate("upgrade", "head")
        migrate("upgrade", "head")
        migrate("check")
        with db_engine.begin() as db:
            assert (
                db.execute(
                    text("SELECT * FROM documents WHERE id=:id"), dict(id=document)
                ).one()
                == before
            )
            assert db.scalar(text("SELECT count(*) FROM contracts")) == 0
            saved = db.execute(
                text(
                    "INSERT INTO contracts(id,document_id,client_id,created_by) VALUES(:id,:document,:client,:actor) RETURNING created_at,updated_at"
                ),
                dict(id=uuid4(), document=document, client=client, actor=actor),
            ).one()
            assert saved.created_at.tzinfo and saved.updated_at.tzinfo
        migrate("downgrade", "0008")
        with db_engine.connect() as db:
            assert db.scalar(text("SELECT to_regclass('contracts')")) is None
            assert (
                db.execute(
                    text("SELECT * FROM documents WHERE id=:id"), dict(id=document)
                ).one()
                == before
            )
        migrate("upgrade", "head")
    finally:
        migrate("upgrade", "head")
        with db_engine.begin() as db:
            db.execute(
                text("DELETE FROM contracts WHERE document_id=:id"), dict(id=document)
            )
            db.execute(text("DELETE FROM documents WHERE id=:id"), dict(id=document))
            db.execute(text("DELETE FROM clients WHERE id=:id"), dict(id=client))
            db.execute(text("DELETE FROM users WHERE id=:id"), dict(id=actor))


@pytest.mark.parametrize(
    "change",
    [
        "contract_number=' '",
        "contract_date='2026-11-29',valid_until='2026-11-28'",
        "document_id='00000000-0000-0000-0000-000000000001'",
        "client_id='00000000-0000-0000-0000-000000000001'",
        "created_by='00000000-0000-0000-0000-000000000001'",
    ],
)
def test_contract_database_constraints(db_session, deal_data, change):
    actor = deal_data["admin"]
    client = deal_data["client"]
    document = Document(
        document_type="contract",
        title="A",
        original_filename="a.pdf",
        storage_key=str(uuid4()),
        content_type="application/pdf",
        size_bytes=1,
        client_id=client.id,
        uploaded_by=actor.id,
    )
    db_session.add(document)
    db_session.flush()
    contract = Contract(
        document_id=document.id, client_id=client.id, created_by=actor.id
    )
    db_session.add(contract)
    db_session.flush()
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.execute(
            text(f"UPDATE contracts SET {change} WHERE id=:id"), dict(id=contract.id)
        )
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(
            Contract(document_id=document.id, client_id=client.id, created_by=actor.id)
        )
        db_session.flush()
