import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
from sqlalchemy import text


def test_upgrade_from_0005_preserves_existing_records(db_engine):
    root = Path(__file__).parents[1]
    env = dict(os.environ, DATABASE_URL=os.environ["CRM_TEST_DATABASE_URL"])

    def migrate(*args):
        subprocess.run(
            [sys.executable, "-m", "alembic", *args], cwd=root, env=env, check=True
        )

    migrate("downgrade", "0005")
    actor, client, contact = uuid4(), uuid4(), uuid4()
    try:
        with db_engine.begin() as db:
            stages = db.execute(
                text("SELECT id,code,name,position FROM deal_stages ORDER BY position")
            ).all()
            db.execute(
                text(
                    "INSERT INTO users(id,email,password_hash,full_name,role) VALUES(:id,:email,'test-only','Migration','admin')"
                ),
                {"id": actor, "email": f"{actor}@example.com"},
            )
            db.execute(
                text(
                    "INSERT INTO clients(id,client_type,display_name,created_by) VALUES(:id,'company','Existing',:actor)"
                ),
                {"id": client, "actor": actor},
            )
            db.execute(
                text(
                    "INSERT INTO contacts(id,client_id,first_name) VALUES(:id,:client,'Existing contact')"
                ),
                {"id": contact, "client": client},
            )
        migrate("upgrade", "head")
        migrate("upgrade", "head")
        migrate("check")
        with db_engine.begin() as db:
            assert (
                db.execute(
                    text(
                        "SELECT id,code,name,position FROM deal_stages ORDER BY position"
                    )
                ).all()
                == stages
            )
            assert (
                db.scalar(
                    text("SELECT client_id FROM contacts WHERE id=:id"), {"id": contact}
                )
                == client
            )
            assert db.execute(
                text("SELECT id,default_currency FROM company_settings")
            ).all() == [(1, "RUB")]
            result = db.execute(
                text(
                    "INSERT INTO deals(id,title,client_id,contact_id,owner_user_id,created_by,stage_id) VALUES(:id,'Migrated',:client,:contact,:actor,:actor,:stage) RETURNING amount,currency"
                ),
                {
                    "id": uuid4(),
                    "client": client,
                    "contact": contact,
                    "actor": actor,
                    "stage": stages[0].id,
                },
            ).one()
            assert result.amount == 0 and result.currency == "RUB"
        migrate("downgrade", "0005")
        with db_engine.begin() as db:
            assert db.scalar(text("SELECT to_regclass('deals')")) is None
            assert db.scalar(text("SELECT to_regclass('company_settings')")) is None
            assert (
                db.scalar(text("SELECT to_regprocedure('crm_default_currency()')"))
                is None
            )
            assert (
                db.scalar(text("SELECT to_regprocedure('crm_require_active_stage()')"))
                is None
            )
            assert (
                db.scalar(
                    text("SELECT first_name FROM contacts WHERE id=:id"),
                    {"id": contact},
                )
                == "Existing contact"
            )
        migrate("upgrade", "head")
    finally:
        migrate("upgrade", "head")
        with db_engine.begin() as db:
            db.execute(text("DELETE FROM deals WHERE created_by=:id"), {"id": actor})
            db.execute(text("DELETE FROM contacts WHERE id=:id"), {"id": contact})
            db.execute(text("DELETE FROM clients WHERE id=:id"), {"id": client})
            db.execute(text("DELETE FROM users WHERE id=:id"), {"id": actor})


def test_stage_seed_runs_in_separate_process(db_engine):
    result = subprocess.run(
        [sys.executable, "-m", "app.modules.deals.seed"],
        cwd=Path(__file__).parents[1],
        env=dict(os.environ, DATABASE_URL=os.environ["CRM_TEST_DATABASE_URL"]),
        check=True,
        capture_output=True,
        text=True,
    )
    assert "Создано начальных этапов: 0" in result.stdout
