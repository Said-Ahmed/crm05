from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.core.security import hash_password, verify_password, token_hash
from app.modules.auth.models import UserSession
from app.modules.auth.router import limiter
from app.modules.auth.service import now
from app.modules.users.models import User


@pytest.fixture(autouse=True)
def clear_limiter():
    limiter.entries.clear()
    yield
    limiter.entries.clear()


@pytest.fixture
def user(db_session):
    user = User(
        email="sales@example.com",
        full_name="Sales",
        role="sales",
        password_hash=hash_password("test-password"),
    )
    db_session.add(user)
    db_session.commit()
    return user


def headers(client):
    return {"X-CSRF-Token": client.post("/api/v1/auth/csrf").json()["csrf_token"]}


def login(client, password="test-password"):
    return client.post(
        "/api/v1/auth/login",
        headers=headers(client),
        json={"email": "SALES@example.com", "password": password},
    )


def test_argon():
    digest = hash_password("secret")
    assert digest.startswith("$argon2id$")
    assert verify_password("secret", digest)
    assert not verify_password("wrong", digest)
    assert not verify_password("secret", "invalid")


def test_login_refresh_logout(db_client, db_session, user):
    result = login(db_client)
    assert result.status_code == 200
    cookie = result.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie
    token = db_client.cookies["crm_session"]
    session = db_session.scalar(select(UserSession))
    assert session.session_token_hash == token_hash(token)
    assert token not in session.session_token_hash
    assert user.last_login_at is not None
    assert "password" not in result.text
    old_csrf = headers(db_client)
    result = db_client.post("/api/v1/auth/refresh", headers=old_csrf)
    assert result.status_code == 200
    assert db_client.cookies["crm_session"] != token
    db_session.refresh(session)
    assert session.revoked_at is not None
    assert db_client.post("/api/v1/auth/refresh", headers=old_csrf).status_code == 403
    assert (
        db_client.post("/api/v1/auth/logout", headers=headers(db_client)).status_code
        == 204
    )
    assert "crm_session" not in db_client.cookies
    assert (
        db_client.post("/api/v1/auth/refresh", headers=headers(db_client)).status_code
        == 401
    )


@pytest.mark.parametrize("kind", ["wrong", "unknown", "inactive"])
def test_invalid_credentials(db_client, db_session, user, kind):
    if kind == "inactive":
        user.is_active = False
        db_session.commit()
    if kind == "unknown":
        user.email = "other@example.com"
        db_session.commit()
    result = login(db_client, "wrong" if kind == "wrong" else "test-password")
    assert result.status_code == 401
    assert result.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert db_session.scalar(select(UserSession)) is None


@pytest.mark.parametrize("kind", ["expired", "revoked", "blocked", "forged"])
def test_invalid_sessions(db_client, db_session, user, kind):
    assert login(db_client).status_code == 200
    session = db_session.scalar(select(UserSession))
    if kind == "expired":
        session.expires_at = now() - timedelta(seconds=1)
    elif kind == "revoked":
        session.revoked_at = now()
    elif kind == "blocked":
        user.is_active = False
    else:
        db_client.cookies.set("crm_session", "forged")
    db_session.commit()
    assert (
        db_client.post("/api/v1/auth/refresh", headers=headers(db_client)).status_code
        == 401
    )


def test_csrf(db_client, user):
    body = {"email": user.email, "password": "test-password"}
    assert db_client.post("/api/v1/auth/login", json=body).status_code == 403
    h = headers(db_client)
    h["Origin"] = "https://evil.example"
    assert db_client.post("/api/v1/auth/login", headers=h, json=body).status_code == 403


def test_rotated_token_cannot_be_replayed(db_client, db_session, user):
    from app.core.config import get_settings
    from app.core.exceptions import DomainError
    from app.modules.auth.service import refresh

    assert login(db_client).status_code == 200
    old = db_client.cookies["crm_session"]
    assert (
        db_client.post("/api/v1/auth/refresh", headers=headers(db_client)).status_code
        == 200
    )
    with pytest.raises(DomainError) as exc:
        refresh(db_session, old, get_settings())
    assert exc.value.status_code == 401


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
def test_roles(db_session, role):
    item = User(
        email=f"{role}@example.com",
        full_name=role,
        role=role,
        password_hash=hash_password("test"),
    )
    db_session.add(item)
    db_session.flush()
    assert item.id is not None


def test_production_requires_secure_cookie():
    from app.core.config import Settings
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="production",
            cookie_secure=False,
            app_secret_key="test",
            database_url="postgresql+psycopg://test:test@localhost/test",
        )


def test_rate_limit(db_client, user):
    for _ in range(10):
        assert login(db_client, "wrong").status_code == 401
    assert login(db_client).status_code == 429


def test_secure_cookie(db_client, app, user):
    from app.core.config import get_settings

    app.dependency_overrides[get_settings] = lambda: get_settings().model_copy(
        update={"cookie_secure": True}
    )
    db_client.base_url = "https://testserver"
    result = login(db_client)
    assert result.status_code == 200
    assert "Secure" in result.headers["set-cookie"]


@pytest.mark.parametrize("kind", ["role", "email"])
def test_database_constraints(db_session, user, kind):
    duplicate = User(
        email="SALES@example.com" if kind == "email" else "new@example.com",
        full_name="Test",
        role="sales" if kind == "email" else "owner",
        password_hash=hash_password("test"),
    )
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(duplicate)
            db_session.flush()
