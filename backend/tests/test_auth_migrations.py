import os
from pathlib import Path
import subprocess
import sys


def test_migration_upgrade_downgrade(db_engine):
    root = Path(__file__).parents[1]
    env = dict(os.environ, DATABASE_URL=os.environ["CRM_TEST_DATABASE_URL"])
    for args in [
        ("downgrade", "base"),
        ("upgrade", "0001"),
        ("upgrade", "0002"),
        ("upgrade", "0003"),
        ("upgrade", "head"),
        ("upgrade", "head"),
        ("check",),
    ]:
        subprocess.run(
            [sys.executable, "-m", "alembic", *args], cwd=root, env=env, check=True
        )
