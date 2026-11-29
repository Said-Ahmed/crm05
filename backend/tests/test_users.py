import json
from contextlib import nullcontext
from uuid import uuid4
import pytest
from sqlalchemy import select
from app.core.exceptions import DomainError
from app.core.security import hash_password, verify_password
from app.modules.audit.models import AuditLog
from app.modules.auth.router import limiter
from app.modules.users.models import User
from app.modules.users.schemas import UserCreate
from app.modules.users.service import create_user


@pytest.fixture(autouse=True)
def reset_limiter():
    limiter.entries.clear()


@pytest.fixture
def admin(db_session):
    user = User(
        email="admin@example.com",
        full_name="Admin",
        role="admin",
        password_hash=hash_password("initial-password"),
    )
    db_session.add(user)
    db_session.commit()
    return user


def csrf(client):
    return {"X-CSRF-Token": client.post("/api/v1/auth/csrf").json()["csrf_token"]}


def login(client, email="admin@example.com", password="initial-password"):
    return client.post(
        "/api/v1/auth/login",
        headers=csrf(client),
        json={"email": email, "password": password},
    )


def test_me(db_client, admin):
    assert db_client.get("/api/v1/auth/me").status_code == 401
    assert db_client.get("/api/v1/users").status_code == 401
    assert login(db_client).status_code == 200
    response = db_client.get("/api/v1/auth/me")
    assert response.json()["id"] == str(admin.id)
    assert "password" not in response.text
    assert "session_token" not in response.text


def test_page_limit_and_csrf(db_client, app, admin):
    from app.core.config import get_settings

    login(db_client)
    app.dependency_overrides[get_settings] = lambda: get_settings().model_copy(
        update={"max_page_size": 5}
    )
    assert db_client.get("/api/v1/users?page_size=6").status_code == 422
    assert (
        db_client.patch(
            f"/api/v1/users/{admin.id}", json={"full_name": "New"}
        ).status_code
        == 403
    )


def test_admin_lifecycle(db_client, db_session, admin):
    login(db_client)
    response = db_client.post(
        "/api/v1/users",
        headers=csrf(db_client),
        json={
            "email": "other@example.com",
            "full_name": "Other",
            "role": "sales",
            "password": "other-password",
        },
    )
    assert response.status_code == 201, response.text
    target = response.json()["id"]
    assert "password" not in response.text
    assert db_client.get("/api/v1/users?page_size=1").json()["total"] == 2
    assert len(db_client.get("/api/v1/users?page_size=1").json()["items"]) == 1
    assert db_client.get(f"/api/v1/users/{target}").status_code == 200
    assert (
        db_client.patch(
            f"/api/v1/users/{target}",
            headers=csrf(db_client),
            json={"full_name": "New Name"},
        ).json()["full_name"]
        == "New Name"
    )
    assert (
        db_client.patch(
            f"/api/v1/users/{target}/role",
            headers=csrf(db_client),
            json={"role": "manager"},
        ).json()["role"]
        == "manager"
    )
    assert (
        db_client.patch(
            f"/api/v1/users/{target}/status",
            headers=csrf(db_client),
            json={"is_active": False},
        ).json()["is_active"]
        is False
    )
    logs = db_session.scalars(select(AuditLog)).all()
    assert len(logs) == 4
    assert "other-password" not in json.dumps([l.new_values for l in logs])


@pytest.mark.parametrize("role", ["sales", "manager"])
def test_admin_only(db_client, db_session, admin, role):
    admin.role = role
    db_session.commit()
    login(db_client)
    assert db_client.get("/api/v1/users").status_code == 403
    assert (
        db_client.patch(
            f"/api/v1/users/{admin.id}/role",
            headers=csrf(db_client),
            json={"role": "admin"},
        ).status_code
        == 403
    )
    assert (
        db_client.post(
            "/api/v1/users",
            headers=csrf(db_client),
            json={
                "email": "new@example.com",
                "full_name": "New",
                "role": "admin",
                "password": "long-password",
            },
        ).status_code
        == 403
    )


def test_last_admin_and_errors(db_client, admin):
    login(db_client)
    for path, body in [("role", {"role": "sales"}), ("status", {"is_active": False})]:
        response = db_client.patch(
            f"/api/v1/users/{admin.id}/{path}", headers=csrf(db_client), json=body
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "LAST_ADMIN"
    assert db_client.get(f"/api/v1/users/{uuid4()}").status_code == 404
    assert db_client.get("/api/v1/users?page_size=101").status_code == 422
    assert (
        db_client.patch(
            f"/api/v1/users/{admin.id}", headers=csrf(db_client), json={"role": "sales"}
        ).status_code
        == 422
    )
    assert (
        db_client.post(
            "/api/v1/users",
            headers=csrf(db_client),
            json={
                "email": "ADMIN@example.com",
                "full_name": "Duplicate",
                "password": "initial-password",
            },
        ).status_code
        == 409
    )


def test_password_change(db_client, db_session, admin):
    login(db_client)
    token = db_client.cookies["crm_session"]
    body = {"current_password": "wrong", "new_password": "replacement-password"}
    assert (
        db_client.post(
            "/api/v1/auth/change-password", headers=csrf(db_client), json=body
        ).status_code
        == 400
    )
    body["current_password"] = "initial-password"
    assert db_client.post("/api/v1/auth/change-password", json=body).status_code == 403
    response = db_client.post(
        "/api/v1/auth/change-password", headers=csrf(db_client), json=body
    )
    assert response.status_code == 204
    assert "crm_session" not in db_client.cookies
    assert verify_password("replacement-password", admin.password_hash)
    db_client.cookies.set("crm_session", token)
    assert db_client.get("/api/v1/auth/me").status_code == 401
    assert login(db_client, password="initial-password").status_code == 401
    assert login(db_client, password="replacement-password").status_code == 200


@pytest.mark.parametrize(
    "action,body", [("status", {"is_active": False}), ("role", {"role": "sales"})]
)
def test_change_revokes_session(db_client, db_session, admin, action, body):
    second = User(
        email="second@example.com",
        full_name="Second",
        role="admin",
        password_hash=hash_password("initial-password"),
    )
    db_session.add(second)
    db_session.commit()
    login(db_client)
    assert (
        db_client.patch(
            f"/api/v1/users/{admin.id}/{action}", headers=csrf(db_client), json=body
        ).status_code
        == 200
    )
    assert db_client.get("/api/v1/auth/me").status_code == 401


def test_bootstrap_and_cli(db_session, monkeypatch, capsys):
    from app import cli

    monkeypatch.setattr(
        "sys.argv",
        ["crm-admin", "--email", "first@example.com", "--full-name", "First"],
    )
    monkeypatch.setattr(cli, "getpass", lambda prompt: "bootstrap-password")
    monkeypatch.setattr(
        cli, "get_session_factory", lambda: lambda: nullcontext(db_session)
    )
    cli.main()
    assert "bootstrap-password" not in capsys.readouterr().out
    user = db_session.scalar(select(User))
    assert user.role == "admin" and verify_password(
        "bootstrap-password", user.password_hash
    )
    with pytest.raises(SystemExit) as error:
        cli.main()
    assert error.value.code == 1
