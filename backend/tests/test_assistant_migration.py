import os, subprocess, sys
from pathlib import Path
from sqlalchemy import text


def test_index_migration_roundtrip_preserves_documents(db_engine):
    def migrate(*args):
        subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=Path(__file__).parents[1],
            env=dict(os.environ, DATABASE_URL=os.environ["CRM_TEST_DATABASE_URL"]),
            check=True,
        )

    migrate("downgrade", "0012")
    with db_engine.connect() as db:
        before = db.scalar(text("SELECT count(*) FROM documents"))
    try:
        migrate("upgrade", "head")
        migrate("check")
        with db_engine.connect() as db:
            assert db.scalar(text("SELECT count(*) FROM documents")) == before
            assert (
                db.scalar(
                    text(
                        "SELECT count(*) FROM pg_indexes WHERE indexname='ix_assistant_chunks_search'"
                    )
                )
                == 1
            )
        migrate("downgrade", "0012")
        with db_engine.connect() as db:
            assert db.scalar(text("SELECT count(*) FROM documents")) == before
    finally:
        migrate("upgrade", "head")
