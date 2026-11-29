import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
from sqlalchemy import text


def test_upgrade_from_0004_preserves_clients_and_seeds_once(db_engine):
    root = Path(__file__).parents[1]
    env = dict(os.environ, DATABASE_URL=os.environ["CRM_TEST_DATABASE_URL"])

    def migrate(*args):
        subprocess.run(
            [sys.executable, "-m", "alembic", *args], cwd=root, env=env, check=True
        )

    migrate("downgrade", "0004")
    user_id, client_id = uuid4(), uuid4()
    with db_engine.begin() as db:
        db.execute(
            text(
                "INSERT INTO users(id,email,password_hash,full_name,role) VALUES(:id,:email,'migration-only','Migration','sales')"
            ),
            {"id": user_id, "email": f"{user_id}@example.com"},
        )
        db.execute(
            text(
                "INSERT INTO clients(id,client_type,display_name,created_by) VALUES(:id,'company','Existing client',:actor)"
            ),
            {"id": client_id, "actor": user_id},
        )
    migrate("upgrade", "head")
    with db_engine.begin() as db:
        rows = db.execute(
            text(
                "SELECT id,code,name,position,is_active,is_system,is_won,is_lost FROM deal_stages ORDER BY position"
            )
        ).all()
        assert [row.code for row in rows] == [
            "new",
            "negotiation",
            "commercial_offer",
            "won",
            "lost",
        ]
        assert all(row.is_active and row.is_system for row in rows)
        assert (
            db.scalar(
                text("SELECT display_name FROM clients WHERE id=:id"), {"id": client_id}
            )
            == "Existing client"
        )
    migrate("upgrade", "head")
    migrate("check")
    with db_engine.begin() as db:
        assert (
            db.execute(
                text(
                    "SELECT id,code,name,position,is_active,is_system,is_won,is_lost FROM deal_stages ORDER BY position"
                )
            ).all()
            == rows
        )
        indexes = dict(
            db.execute(
                text(
                    "SELECT indexname,indexdef FROM pg_indexes WHERE tablename='deal_stages'"
                )
            ).all()
        )
        assert (
            "UNIQUE" in indexes["uq_deal_stages_won"]
            and "is_active" not in indexes["uq_deal_stages_won"]
        )
        assert (
            "UNIQUE" in indexes["uq_deal_stages_lost"]
            and "is_active" not in indexes["uq_deal_stages_lost"]
        )
        db.execute(text("DELETE FROM clients WHERE id=:id"), {"id": client_id})
        db.execute(text("DELETE FROM users WHERE id=:id"), {"id": user_id})
