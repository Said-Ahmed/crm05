import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
from sqlalchemy import text


def test_history_upgrade_from_0006_preserves_deal(db_engine):
    def migrate(*args):
        subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=Path(__file__).parents[1],
            env=dict(os.environ, DATABASE_URL=os.environ["CRM_TEST_DATABASE_URL"]),
            check=True,
        )

    migrate("downgrade", "0006")
    actor, client, deal = uuid4(), uuid4(), uuid4()
    try:
        with db_engine.begin() as db:
            db.execute(
                text(
                    "INSERT INTO users(id,email,password_hash,full_name,role) VALUES(:id,:email,'test-only','History migration','admin')"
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
                    "INSERT INTO deals(id,title,client_id,owner_user_id,created_by,stage_id,amount,currency) VALUES(:id,'Existing',:client,:actor,:actor,(SELECT id FROM deal_stages WHERE code='new'),12345.67,'EUR')"
                ),
                dict(id=deal, client=client, actor=actor),
            )
            before = db.execute(
                text("SELECT * FROM deals WHERE id=:id"), dict(id=deal)
            ).one()
        migrate("upgrade", "head")
        migrate("upgrade", "head")
        migrate("check")
        with db_engine.begin() as db:
            assert (
                db.execute(
                    text("SELECT * FROM deals WHERE id=:id"), dict(id=deal)
                ).one()
                == before
            )
            assert db.scalar(text("SELECT count(*) FROM deal_stage_history")) == 0
            row = db.execute(
                text(
                    "INSERT INTO deal_stage_history(id,deal_id,new_stage_id,changed_by) VALUES(:id,:deal,:stage,:actor) RETURNING changed_at"
                ),
                dict(id=uuid4(), deal=deal, stage=before.stage_id, actor=actor),
            ).one()
            assert row.changed_at.tzinfo
        migrate("downgrade", "0006")
        with db_engine.begin() as db:
            assert db.scalar(text("SELECT to_regclass('deal_stage_history')")) is None
            assert (
                db.execute(
                    text("SELECT * FROM deals WHERE id=:id"), dict(id=deal)
                ).one()
                == before
            )
        migrate("upgrade", "head")
    finally:
        migrate("upgrade", "head")
        with db_engine.begin() as db:
            db.execute(
                text("DELETE FROM deal_stage_history WHERE deal_id=:id"), dict(id=deal)
            )
            db.execute(text("DELETE FROM deals WHERE id=:id"), dict(id=deal))
            db.execute(text("DELETE FROM clients WHERE id=:id"), dict(id=client))
            db.execute(text("DELETE FROM users WHERE id=:id"), dict(id=actor))
