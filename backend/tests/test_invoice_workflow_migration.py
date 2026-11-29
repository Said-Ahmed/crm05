import os, subprocess, sys
from pathlib import Path
from uuid import uuid4
from sqlalchemy import text


def test_workflow_upgrade_and_downgrade_preserve_old_draft_and_config(db_engine):
    def migrate(*args):
        subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=Path(__file__).parents[1],
            env=dict(os.environ, DATABASE_URL=os.environ["CRM_TEST_DATABASE_URL"]),
            check=True,
        )

    migrate("downgrade", "0011")
    actor, client, invoice = uuid4(), uuid4(), uuid4()
    try:
        with db_engine.begin() as db:
            db.execute(
                text(
                    "INSERT INTO users(id,email,password_hash,full_name,role) VALUES(:id,:email,'test-only','Workflow migration','admin')"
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
                    "INSERT INTO invoices(id,client_id,created_by,total,currency) VALUES(:id,:client,:actor,100.01,'EUR')"
                ),
                dict(id=invoice, client=client, actor=actor),
            )
            before = db.execute(
                text("SELECT id,status,total,currency FROM invoices WHERE id=:id"),
                dict(id=invoice),
            ).one()
        migrate("upgrade", "head")
        migrate("upgrade", "head")
        migrate("check")
        with db_engine.begin() as db:
            assert (
                db.execute(
                    text("SELECT id,status,total,currency FROM invoices WHERE id=:id"),
                    dict(id=invoice),
                ).one()
                == before
            )
            assert (
                db.scalar(text("SELECT company_name FROM company_settings WHERE id=1"))
                is None
            )
            assert (
                db.scalar(
                    text("SELECT company_snapshot FROM invoices WHERE id=:id"),
                    dict(id=invoice),
                )
                is None
            )
        migrate("downgrade", "0011")
        with db_engine.connect() as db:
            assert (
                db.execute(
                    text("SELECT id,status,total,currency FROM invoices WHERE id=:id"),
                    dict(id=invoice),
                ).one()
                == before
            )
    finally:
        migrate("upgrade", "head")
        with db_engine.begin() as db:
            db.execute(text("DELETE FROM invoices WHERE id=:id"), dict(id=invoice))
            db.execute(text("DELETE FROM clients WHERE id=:id"), dict(id=client))
            db.execute(text("DELETE FROM users WHERE id=:id"), dict(id=actor))
