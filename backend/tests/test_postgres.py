from sqlalchemy import text


def test_database_health(db_client):
    assert db_client.get("/api/v1/health").json() == {"status": "ok"}


def test_session_commit_is_isolated(db_session):
    db_session.execute(text("CREATE TABLE fixture_probe (id integer)"))
    db_session.execute(text("INSERT INTO fixture_probe VALUES (1)"))
    db_session.commit()
    assert db_session.scalar(text("SELECT count(*) FROM fixture_probe")) == 1


def test_previous_transaction_was_cleaned(db_session):
    assert db_session.scalar(text("SELECT to_regclass('fixture_probe')")) is None


def test_migration_and_utc(db_session):
    assert db_session.scalar(text("SELECT version_num FROM alembic_version")) == "0013"
    assert db_session.scalar(text("SHOW timezone")) == "UTC"
