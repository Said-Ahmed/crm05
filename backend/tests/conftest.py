import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

# Safe defaults for API-only tests. No connection is made to this address.
os.environ.setdefault("APP_SECRET_KEY", "pytest-only-secret")
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost:1/crm_test")

from app.core.config import get_settings
from app.core.database import get_db
from app.main import create_app
from fastapi.testclient import TestClient


@pytest.fixture
def app():
    get_settings.cache_clear()
    application = create_app()
    yield application
    application.dependency_overrides.clear()
    get_settings.cache_clear()


@pytest.fixture
def client(app):
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def db_engine():
    url = os.environ.get("CRM_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set CRM_TEST_DATABASE_URL to run PostgreSQL integration tests")
    if make_url(url).database != "crm_test":
        pytest.fail("Integration tests require a dedicated database named crm_test")
    root = Path(__file__).parents[1]
    env = dict(os.environ, DATABASE_URL=url)
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"],
                   cwd=root, env=env, check=True)
    engine = create_engine(url, connect_args={"options": "-c timezone=UTC"})
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(db_engine):
    with db_engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.fixture
def db_client(app, db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
