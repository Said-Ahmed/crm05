from uuid import uuid4
from datetime import timedelta
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from app.core.security import token_hash
from app.modules.auth.models import UserSession
from app.modules.auth.service import now
from app.modules.settings.models import CompanySettings
from app.modules.users.models import User


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
def test_supported_currency_list(db_client, db_session, role):
    user = User(
        email=f"{uuid4()}@example.com",
        full_name=role,
        role=role,
        password_hash="test-only",
    )
    db_session.add(user)
    db_session.flush()
    token = str(uuid4())
    session = UserSession(
        user_id=user.id,
        session_token_hash=token_hash(token),
        expires_at=now() + timedelta(minutes=10),
    )
    db_session.add(session)
    db_session.flush()
    db_client.cookies.set("crm_session", token)
    response = db_client.get("/api/v1/currencies")
    assert response.status_code == 200
    assert [c["code"] for c in response.json()["items"]] == ["RUB", "EUR", "USD"]
    assert all(c["symbol"] and c["name"] for c in response.json()["items"])
    assert (
        db_client.get("/api/v1/currencies?page=2&page_size=2").json()["items"][0][
            "code"
        ]
        == "USD"
    )
    assert db_client.get("/api/v1/currencies?page=99").json()["items"] == []
    for query in ("page=0", "page_size=101"):
        assert db_client.get("/api/v1/currencies?" + query).status_code == 422
    session.revoked_at = now()
    db_session.flush()
    assert db_client.get("/api/v1/currencies").status_code == 401


def test_currency_list_requires_session(client):
    assert client.get("/api/v1/currencies").status_code == 401


def test_company_currency_singleton_and_supported_codes(db_session):
    row = db_session.get(CompanySettings, 1)
    assert row.default_currency == "RUB"
    with pytest.raises(ValueError):
        row.default_currency = "ZZZ"
    for statement in [
        "INSERT INTO company_settings(id,default_currency) VALUES(2,'RUB')",
        "UPDATE company_settings SET default_currency='ZZZ'",
    ]:
        with pytest.raises(IntegrityError):
            with db_session.begin_nested():
                db_session.execute(text(statement))
