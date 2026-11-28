import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import text
from app.core.database import get_db, get_engine


@pytest.mark.skipif(not os.getenv("CRM_TEST_DATABASE_URL"), reason="Requires isolated PostgreSQL")
def test_postgres_and_migrations(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ["CRM_TEST_DATABASE_URL"])
    from app.core.config import get_settings
    get_settings.cache_clear()
    root = Path(__file__).parents[1]
    for args in [("upgrade", "head"), ("upgrade", "head"), ("downgrade", "base"), ("upgrade", "head"), ("check",)]:
        subprocess.run([sys.executable, "-m", "alembic", *args], cwd=root, check=True)
    with get_engine().connect() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0001"
        assert connection.scalar(text("SHOW timezone")) == "UTC"
    dependency = get_db()
    session = next(dependency)
    assert session.scalar(text("SELECT 1")) == 1
    dependency.close()
    assert not session.in_transaction()
    get_engine().dispose()
