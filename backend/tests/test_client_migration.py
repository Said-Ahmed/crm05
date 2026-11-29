import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

from sqlalchemy import text


def test_upgrade_from_0003_preserves_users(db_engine):
    root = Path(__file__).parents[1]
    env = dict(os.environ, DATABASE_URL=os.environ["CRM_TEST_DATABASE_URL"])
    subprocess.run(
        [sys.executable, "-m", "alembic", "downgrade", "0003"],
        cwd=root,
        env=env,
        check=True,
    )
    user_id = uuid4()
    with db_engine.begin() as connection:
        connection.execute(
            text("""
            INSERT INTO users (id,email,password_hash,full_name,role)
            VALUES (:id,:email,'migration-test-only','Migration','sales')
        """),
            {"id": user_id, "email": f"{user_id}@example.com"},
        )
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=root,
        env=env,
        check=True,
    )
    with db_engine.begin() as connection:
        assert (
            connection.scalar(
                text("SELECT full_name FROM users WHERE id=:id"), {"id": user_id}
            )
            == "Migration"
        )
        assert connection.scalar(text("SELECT to_regclass('clients')")) == "clients"
        assert connection.scalar(text("SELECT to_regclass('contacts')")) == "contacts"
        connection.execute(text("DELETE FROM users WHERE id=:id"), {"id": user_id})
