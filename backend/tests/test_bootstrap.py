import importlib.util
import json
import os
from pathlib import Path
import subprocess

import pytest
from sqlalchemy import select, func
from app.bootstrap import bootstrap, CredentialFileError
from app.core.security import verify_password, hash_password
from app.modules.users.models import User
from app.modules.audit.models import AuditLog


def test_create_admin_save_private_credentials_and_retry(db_session, tmp_path):
    path = tmp_path / "private" / "admin.json"
    assert bootstrap(db_session, "owner@example.com", "Владелец", path) == "created"
    data = json.loads(path.read_text())
    user = db_session.scalar(select(User))
    assert user.role == "admin" and user.email == data["email"] == "owner@example.com"
    assert len(data["password"]) >= 32 and verify_password(
        data["password"], user.password_hash
    )
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.parent.stat().st_mode & 0o777 == 0o700
    before = path.read_bytes()
    assert bootstrap(db_session, "other@example.com", "Other", path) == "existing"
    assert (
        path.read_bytes() == before
        and db_session.scalar(select(func.count()).select_from(User)) == 1
    )
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(AuditLog.action == "user.created")
        )
        == 1
    )


def test_existing_admin_is_never_reset_and_no_fake_file(db_session, tmp_path):
    user = User(
        email="manual@example.com",
        full_name="Manual",
        role="admin",
        password_hash=hash_password("existing-password"),
    )
    db_session.add(user)
    db_session.commit()
    path = tmp_path / "private" / "admin.json"
    assert bootstrap(db_session, "new@example.com", "New", path) == "existing"
    assert not path.exists() and verify_password(
        "existing-password", user.password_hash
    )


def test_failed_creation_keeps_credentials_and_reuses_on_retry(
    db_session, tmp_path, monkeypatch
):
    import app.bootstrap as module

    original = module.create_user

    def failed(*args, **kwargs):
        raise RuntimeError("simulated commit failure")

    monkeypatch.setattr(module, "create_user", failed)
    path = tmp_path / "private" / "admin.json"
    with pytest.raises(RuntimeError):
        bootstrap(db_session, "owner@example.com", "Owner", path)
    before = path.read_bytes()
    db_session.rollback()
    monkeypatch.setattr(module, "create_user", original)
    assert bootstrap(db_session, "ignored@example.com", "Ignored", path) == "created"
    assert path.read_bytes() == before
    assert db_session.scalar(select(User.email)) == "owner@example.com"


def test_credentials_symlink_and_public_directory_rejected(db_session, tmp_path):
    folder = tmp_path / "private"
    folder.mkdir(mode=0o700)
    target = tmp_path / "target"
    target.write_text("unchanged")
    path = folder / "admin.json"
    path.symlink_to(target)
    with pytest.raises(OSError):
        bootstrap(db_session, "owner@example.com", "Owner", path)
    assert target.read_text() == "unchanged"
    db_session.rollback()
    path.unlink()
    folder.chmod(0o755)
    with pytest.raises(CredentialFileError):
        bootstrap(db_session, "owner@example.com", "Owner", path)
    assert not path.exists()


def test_generated_env_random_private_and_existing_key_preserved(tmp_path):
    script = Path(__file__).resolve().parents[2] / "scripts" / "init_env.py"
    spec = importlib.util.spec_from_file_location("crm_init_env", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    (tmp_path / ".env.example").write_text(
        "APP_SECRET_KEY=replace\nPOSTGRES_PASSWORD=change\nDATABASE_URL=replace\nGROQ_API_KEY=\n"
    )
    assert module.initialize(tmp_path)
    values = dict(
        line.split("=", 1) for line in (tmp_path / ".env").read_text().splitlines()
    )
    assert (
        len(values["APP_SECRET_KEY"]) >= 48 and len(values["POSTGRES_PASSWORD"]) == 48
    )
    assert (
        values["DATABASE_URL"]
        == f"postgresql+psycopg://crm:{values['POSTGRES_PASSWORD']}@postgres:5432/crm"
    )
    assert (tmp_path / ".env").stat().st_mode & 0o777 == 0o600
    (tmp_path / ".env").write_text("GROQ_API_KEY=already-configured\n")
    assert not module.initialize(tmp_path)
    assert (tmp_path / ".env").read_text() == "GROQ_API_KEY=already-configured\n"


def test_start_shell_order_paths_and_failure_stops_bootstrap(tmp_path):
    import shutil

    source = Path(__file__).resolve().parents[2]
    root = tmp_path / "project with spaces"
    (root / "scripts").mkdir(parents=True)
    for name in ("start.sh", "init_env.py"):
        shutil.copy(source / "scripts" / name, root / "scripts" / name)
    shutil.copy(source / "start.sh", root / "start.sh")
    (root / ".env").write_text("existing-key-kept")
    binaries = tmp_path / "bin"
    binaries.mkdir()
    docker = binaries / "docker"
    docker.write_text("""#!/usr/bin/env python3
import os,sys,json
args=sys.argv[1:]
with open(os.environ['BOOT_TEST_LOG'],'a') as log:log.write(json.dumps(args)+'\\n')
if 'port' in args:print('0.0.0.0:5180')
if 'alembic' in args and os.environ.get('BOOT_TEST_FAIL')=='1':sys.exit(1)
""")
    docker.chmod(0o755)
    log = tmp_path / "calls.jsonl"
    env = dict(
        os.environ,
        PATH=str(binaries) + os.pathsep + os.environ["PATH"],
        BOOT_TEST_LOG=str(log),
    )
    result = subprocess.run(
        ["sh", str(root / "start.sh")],
        cwd=tmp_path,
        env=env,
        text=True,
        capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    calls = [json.loads(s) for s in log.read_text().splitlines()]
    migration = next(i for i, c in enumerate(calls) if "alembic" in c)
    bootstrap_call = next(i for i, c in enumerate(calls) if "app.bootstrap" in c)
    assert (
        migration < bootstrap_call
        and "--user" in calls[bootstrap_call]
        and "-T" in calls[bootstrap_call]
    )
    assert "http://localhost:5180" in result.stdout
    assert (root / ".env").read_text() == "existing-key-kept"
    log.unlink()
    env["BOOT_TEST_FAIL"] = "1"
    result = subprocess.run(
        ["sh", str(root / "start.sh")],
        cwd=tmp_path,
        env=env,
        text=True,
        capture_output=True,
    )
    assert result.returncode != 0
    assert not any(
        "app.bootstrap" in json.loads(s) for s in log.read_text().splitlines()
    )


def test_existing_sales_email_is_not_promoted(db_session, tmp_path):
    from app.core.exceptions import DomainError

    user = User(
        email="owner@example.com",
        full_name="Sales",
        role="sales",
        password_hash=hash_password("existing-password"),
    )
    db_session.add(user)
    db_session.commit()
    path = tmp_path / "private" / "admin.json"
    with pytest.raises(DomainError) as failure:
        bootstrap(db_session, "owner@example.com", "Owner", path)
    assert failure.value.code == "EMAIL_EXISTS"
    assert db_session.get(User, user.id).role == "sales"
    assert verify_password(
        "existing-password", db_session.get(User, user.id).password_hash
    )
