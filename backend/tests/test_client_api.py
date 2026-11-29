from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import token_hash
from app.modules.audit.models import AuditLog
from app.modules.auth.models import UserSession
from app.modules.auth.service import now
from app.modules.clients.models import Client, Contact
from app.modules.users.models import User


@pytest.fixture
def client_actor(db_session):
    def make(role="sales"):
        user = User(
            email=f"{uuid4()}@example.com",
            full_name=role,
            role=role,
            password_hash="unused-in-cookie-session-tests",
        )
        db_session.add(user)
        db_session.flush()
        token = str(uuid4())
        db_session.add(
            UserSession(
                user_id=user.id,
                session_token_hash=token_hash(token),
                expires_at=now() + timedelta(minutes=10),
            )
        )
        db_session.commit()
        return user, token

    return make


def csrf(client):
    return {"X-CSRF-Token": client.post("/api/v1/auth/csrf").json()["csrf_token"]}


def create(client, **fields):
    return client.post(
        "/api/v1/clients",
        headers=csrf(client),
        json={"client_type": "company", "display_name": "Компания", **fields},
    )


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
@pytest.mark.parametrize("kind", ["company", "individual"])
def test_create_read_edit_shared_clients(
    db_client, db_session, client_actor, role, kind
):
    actor, token = client_actor(role)
    author, _ = client_actor()
    other = Client(client_type="individual", display_name="Other", created_by=author.id)
    db_session.add(other)
    db_session.commit()
    db_client.cookies.set("crm_session", token)
    response = create(db_client, client_type=kind, notes="original")
    assert response.status_code == 201, response.text
    record = response.json()
    assert record["created_by"] == str(actor.id)
    assert record["status"] == "potential"
    assert record["archived_at"] is None
    assert record["created_at"] and record["updated_at"]
    assert not {"website", "country", "owner_user_id"} & record.keys()
    assert db_client.get(f"/api/v1/clients/{other.id}").status_code == 200
    edited = db_client.patch(
        f"/api/v1/clients/{other.id}",
        headers=csrf(db_client),
        json={"display_name": "Changed by another user", "notes": None},
    )
    assert edited.status_code == 200
    assert edited.json()["created_by"] == str(author.id)
    assert edited.json()["notes"] is None
    assert db_client.get("/api/v1/clients").json()["total"] == 2
    logs = db_session.scalars(
        select(AuditLog)
        .where(AuditLog.entity_type == "client")
        .order_by(AuditLog.created_at, AuditLog.action)
    ).all()
    assert len(logs) == 2
    assert all(log.user_id == actor.id for log in logs)
    update = next(log for log in logs if log.action == "client.updated")
    assert update.old_values["display_name"] == "Other"
    assert update.new_values["display_name"] == "Changed by another user"


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
def test_archive_permissions_and_preservation(
    db_client, db_session, client_actor, role
):
    _, token = client_actor(role)
    db_client.cookies.set("crm_session", token)
    record = create(db_client).json()
    client_id = record["id"]
    contact = Contact(first_name="Contact", client_id=client_id)
    db_session.add(contact)
    db_session.commit()
    response = db_client.post(
        f"/api/v1/clients/{client_id}/archive", headers=csrf(db_client)
    )
    assert response.status_code == (403 if role == "sales" else 200)
    if role != "sales":
        archived = response.json()
        assert archived["status"] == "archived" and archived["archived_at"]
        repeated = db_client.post(
            f"/api/v1/clients/{client_id}/archive", headers=csrf(db_client)
        )
        assert repeated.json()["archived_at"] == archived["archived_at"]
        assert db_client.get(f"/api/v1/clients/{client_id}").status_code == 200
        assert db_client.get("/api/v1/clients").json()["total"] == 1
        assert (
            db_client.patch(
                f"/api/v1/clients/{client_id}",
                headers=csrf(db_client),
                json={"notes": "forbidden"},
            ).status_code
            == 409
        )
        assert (
            db_session.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.action == "client.archived")
            )
            == 1
        )
    else:
        assert (
            db_client.get(f"/api/v1/clients/{client_id}").json()["status"]
            == "potential"
        )
    assert db_session.get(Contact, contact.id).client_id is not None


def test_pagination(db_client, client_actor, app):
    from app.core.config import get_settings

    _, token = client_actor()
    db_client.cookies.set("crm_session", token)
    assert db_client.get("/api/v1/clients").json()["items"] == []
    ids = {create(db_client, display_name=str(i)).json()["id"] for i in range(3)}
    pages = [
        db_client.get(f"/api/v1/clients?page={i}&page_size=1").json() for i in (1, 2, 3)
    ]
    assert {p["items"][0]["id"] for p in pages} == ids
    assert all(p["total"] == 3 for p in pages)
    assert db_client.get("/api/v1/clients?page=4&page_size=1").json()["items"] == []
    for query in ("page=0", "page_size=0", "page_size=101"):
        assert db_client.get("/api/v1/clients?" + query).status_code == 422
    app.dependency_overrides[get_settings] = lambda: get_settings().model_copy(
        update={"max_page_size": 5}
    )
    assert db_client.get("/api/v1/clients?page_size=6").status_code == 422


def test_invalid_requests_and_missing_ids(db_client, db_session, client_actor):
    _, token = client_actor("admin")
    db_client.cookies.set("crm_session", token)
    record = create(db_client, notes="original").json()
    for body in (
        {"status": "archived"},
        {"archived_at": now().isoformat()},
        {"created_by": str(uuid4())},
        {"owner_user_id": str(uuid4())},
        {"display_name": None},
        {"website": "example.com"},
    ):
        assert (
            db_client.patch(
                f"/api/v1/clients/{record['id']}", headers=csrf(db_client), json=body
            ).status_code
            == 422
        )
    for fields in (
        {"display_name": " "},
        {"client_type": "lead"},
        {"email": "bad"},
        {"created_by": str(uuid4())},
        {"country": "RU"},
        {"status": "archived"},
    ):
        assert create(db_client, **fields).status_code == 422
    for method, suffix in (("get", ""), ("patch", ""), ("post", "/archive")):
        options = {"headers": csrf(db_client)}
        if method == "patch":
            options["json"] = {"notes": "changed"}
        assert (
            getattr(db_client, method)(
                f"/api/v1/clients/{uuid4()}{suffix}", **options
            ).status_code
            == 404
        )
    assert db_client.get("/api/v1/clients/not-a-uuid").status_code == 422
    for payload in ({}, {"notes": "original"}):
        assert (
            db_client.patch(
                f"/api/v1/clients/{record['id']}", headers=csrf(db_client), json=payload
            ).status_code
            == 200
        )
    assert db_session.scalar(select(func.count()).select_from(AuditLog)) == 1


@pytest.mark.parametrize("state", ["anonymous", "expired", "blocked"])
def test_authentication(db_client, db_session, client_actor, state):
    user, token = client_actor()
    record = Client(client_type="company", display_name="Client", created_by=user.id)
    db_session.add(record)
    if state == "expired":
        session = db_session.scalar(
            select(UserSession).where(UserSession.user_id == user.id)
        )
        session.expires_at = now() - timedelta(seconds=1)
    if state == "blocked":
        user.is_active = False
    db_session.commit()
    if state != "anonymous":
        db_client.cookies.set("crm_session", token)
    assert db_client.get("/api/v1/clients").status_code == 401
    assert db_client.get(f"/api/v1/clients/{record.id}").status_code == 401
    assert create(db_client).status_code == 401
    assert (
        db_client.patch(
            f"/api/v1/clients/{record.id}",
            headers=csrf(db_client),
            json={"notes": "changed"},
        ).status_code
        == 401
    )
    assert (
        db_client.post(
            f"/api/v1/clients/{record.id}/archive", headers=csrf(db_client)
        ).status_code
        == 401
    )


def test_csrf(db_client, client_actor):
    _, token = client_actor("admin")
    db_client.cookies.set("crm_session", token)
    record = create(db_client).json()
    assert (
        db_client.post(
            "/api/v1/clients", json={"client_type": "company", "display_name": "Bad"}
        ).status_code
        == 403
    )
    assert (
        db_client.patch(
            f"/api/v1/clients/{record['id']}", json={"notes": "Bad"}
        ).status_code
        == 403
    )
    assert db_client.post(f"/api/v1/clients/{record['id']}/archive").status_code == 403


@pytest.mark.parametrize("operation", ["create", "update", "archive"])
def test_client_and_audit_rollback_together(
    db_client, app, db_session, client_actor, monkeypatch, operation
):
    from app.modules.clients import repository

    _, token = client_actor("admin")
    db_client.cookies.set("crm_session", token)
    initial = (
        create(db_client, notes="original").json() if operation != "create" else None
    )
    connection = db_session.connection()

    def request_db():
        with Session(
            bind=connection, join_transaction_mode="create_savepoint"
        ) as session:
            yield session

    app.dependency_overrides[get_db] = request_db
    original = repository.add_audit

    def fail_after_audit(*args, **kwargs):
        original(*args, **kwargs)
        args[0].flush()
        raise RuntimeError("simulated failure")

    monkeypatch.setattr(repository, "add_audit", fail_after_audit)
    if operation == "create":
        response = create(db_client)
    elif operation == "update":
        response = db_client.patch(
            f"/api/v1/clients/{initial['id']}",
            headers=csrf(db_client),
            json={"notes": "changed"},
        )
    else:
        response = db_client.post(
            f"/api/v1/clients/{initial['id']}/archive", headers=csrf(db_client)
        )
    assert response.status_code == 500
    count = 0 if operation == "create" else 1
    assert db_session.scalar(select(func.count()).select_from(Client)) == count
    assert db_session.scalar(select(func.count()).select_from(AuditLog)) == count
    if initial:
        assert db_session.scalar(select(Client.notes)) == "original"
        assert db_session.scalar(select(Client.status)) == "potential"
        assert db_session.scalar(select(Client.archived_at)) is None
