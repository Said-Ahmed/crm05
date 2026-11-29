import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


def test_document_upgrade_preserves_previous_schema(db_engine):
    def migrate(*args):
        subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=Path(__file__).parents[1],
            env=dict(os.environ, DATABASE_URL=os.environ["CRM_TEST_DATABASE_URL"]),
            check=True,
        )

    migrate("downgrade", "0007")
    actor, client = uuid4(), uuid4()
    try:
        with db_engine.begin() as db:
            db.execute(
                text(
                    "INSERT INTO users(id,email,password_hash,full_name,role) VALUES(:id,:email,'test-only','Documents migration','admin')"
                ),
                dict(id=actor, email=f"{actor}@example.com"),
            )
            db.execute(
                text(
                    "INSERT INTO clients(id,client_type,display_name,created_by) VALUES(:id,'company','Existing',:actor)"
                ),
                dict(id=client, actor=actor),
            )
            before = db.execute(
                text("SELECT * FROM clients WHERE id=:id"), dict(id=client)
            ).one()
        migrate("upgrade", "head")
        migrate("upgrade", "head")
        migrate("check")
        with db_engine.begin() as db:
            assert (
                db.execute(
                    text("SELECT * FROM clients WHERE id=:id"), dict(id=client)
                ).one()
                == before
            )
            assert db.scalar(text("SELECT count(*) FROM documents")) == 0
            params = dict(id=uuid4(), client=client, actor=actor)
            row = db.execute(
                text(
                    "INSERT INTO documents(id,document_type,title,original_filename,storage_key,content_type,size_bytes,client_id,uploaded_by) VALUES(:id,'contract','Contract','a.pdf','migration-key','application/pdf',1,:client,:actor) RETURNING created_at"
                ),
                params,
            ).one()
            assert row.created_at.tzinfo
        migrate("downgrade", "0007")
        with db_engine.connect() as db:
            assert db.scalar(text("SELECT to_regclass('documents')")) is None
        migrate("upgrade", "head")
    finally:
        migrate("upgrade", "head")
        with db_engine.begin() as db:
            db.execute(
                text("DELETE FROM documents WHERE uploaded_by=:id"), dict(id=actor)
            )
            db.execute(text("DELETE FROM clients WHERE id=:id"), dict(id=client))
            db.execute(text("DELETE FROM users WHERE id=:id"), dict(id=actor))


@pytest.mark.parametrize(
    "change",
    [
        "document_type='other'",
        "size_bytes=-1",
        "title=' '",
        "client_id=NULL, deal_id=NULL",
        "client_id='00000000-0000-0000-0000-000000000001'",
        "uploaded_by='00000000-0000-0000-0000-000000000001'",
    ],
)
def test_document_database_constraints(db_session, deal_data, change):
    row = db_session.execute(
        text(
            "INSERT INTO documents(id,document_type,title,original_filename,storage_key,content_type,size_bytes,client_id,uploaded_by) VALUES(:id,'contract','A','a.pdf',:key,'application/pdf',1,:client,:actor) RETURNING id"
        ),
        dict(
            id=uuid4(),
            key=str(uuid4()),
            client=deal_data["client"].id,
            actor=deal_data["admin"].id,
        ),
    ).scalar_one()
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.execute(
            text(f"UPDATE documents SET {change} WHERE id=:id"), dict(id=row)
        )
