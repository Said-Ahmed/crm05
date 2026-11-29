from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.modules.audit.models import AuditLog
from app.modules.clients.models import Contact
from app.modules.auth.service import now
from test_client_api import client_actor, csrf, create


def add(client, **fields):
    return client.post(
        "/api/v1/contacts", headers=csrf(client), json={"first_name": "Имя", **fields}
    )


@pytest.fixture
def context(db_client, client_actor):
    def prepare(role="sales"):
        actor, token = client_actor(role)
        db_client.cookies.set("crm_session", token)
        parent = create(db_client, display_name="Parent").json()
        return actor, parent["id"]

    return prepare


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
def test_contact_lifecycle(db_client, db_session, context, role):
    actor, parent = context(role)
    first = add(db_client, client_id=parent, is_primary=True)
    assert first.status_code == 201, first.text
    first_id = first.json()["id"]
    assert first.json()["client_id"] == parent
    assert first.json()["created_at"] and first.json()["updated_at"]
    second_id = add(db_client, client_id=parent).json()["id"]
    response = db_client.patch(
        f"/api/v1/contacts/{second_id}",
        headers=csrf(db_client),
        json={"is_primary": True, "last_name": "Фамилия"},
    )
    assert response.status_code == 200
    assert response.json()["is_primary"] is True
    assert db_client.get(f"/api/v1/contacts/{first_id}").json()["is_primary"] is False
    listing = db_client.get(f"/api/v1/clients/{parent}/contacts").json()
    assert listing["total"] == 2
    assert (
        db_client.get(
            "/api/v1/contacts", params={"q": "ФАМИЛИЯ", "client_id": parent}
        ).json()["total"]
        == 1
    )
    result = db_client.post(
        f"/api/v1/contacts/{second_id}/archive", headers=csrf(db_client)
    )
    assert result.status_code == (403 if role == "sales" else 200)
    if role != "sales":
        assert result.json()["archived_at"] and result.json()["is_primary"] is False
        again = db_client.post(
            f"/api/v1/contacts/{second_id}/archive", headers=csrf(db_client)
        )
        assert again.json()["archived_at"] == result.json()["archived_at"]
        assert (
            db_client.patch(
                f"/api/v1/contacts/{second_id}",
                headers=csrf(db_client),
                json={"first_name": "New"},
            ).status_code
            == 409
        )
    events = db_session.scalars(
        select(AuditLog).where(AuditLog.entity_type == "contact")
    ).all()
    assert any(e.action == "contact.primary_changed" for e in events)
    assert all(e.user_id == actor.id for e in events)


def test_unlinked_transfer_and_primary_replacement(db_client, context):
    _, parent = context()
    first = add(db_client, client_id=parent, is_primary=True).json()
    second = add(db_client, client_id=parent, is_primary=True).json()
    assert (
        db_client.get(f"/api/v1/contacts/{first['id']}").json()["is_primary"] is False
    )
    unlinked = add(db_client).json()
    assert unlinked["client_id"] is None
    result = db_client.patch(
        f"/api/v1/contacts/{unlinked['id']}",
        headers=csrf(db_client),
        json={"client_id": parent, "is_primary": True, "phone": None},
    )
    assert result.status_code == 200
    assert (
        db_client.get(f"/api/v1/contacts/{second['id']}").json()["is_primary"] is False
    )
    detached = db_client.patch(
        f"/api/v1/contacts/{unlinked['id']}",
        headers=csrf(db_client),
        json={"client_id": None},
    )
    assert detached.status_code == 200 and detached.json()["client_id"] is None


def test_transfer_between_clients(db_client, context):
    _, source = context()
    destination = create(
        db_client, client_type="individual", display_name="Destination"
    ).json()["id"]
    previous = add(db_client, client_id=destination, is_primary=True).json()
    moving = add(db_client, client_id=source, is_primary=True).json()
    response = db_client.patch(
        f"/api/v1/contacts/{moving['id']}",
        headers=csrf(db_client),
        json={"client_id": destination},
    )
    assert response.status_code == 200
    assert response.json()["is_primary"] is True
    assert response.json()["client_id"] == destination
    assert (
        db_client.get(f"/api/v1/contacts/{previous['id']}").json()["is_primary"]
        is False
    )
    assert db_client.get(f"/api/v1/clients/{source}/contacts").json()["total"] == 0


def test_validation_missing_and_pagination(db_client, context):
    _, parent = context()
    contact = add(db_client, client_id=parent).json()
    assert add(db_client, client_id=str(uuid4())).status_code == 404
    for fields in (
        {"first_name": ""},
        {"email": "bad"},
        {"client_id": "bad"},
        {"archived_at": now().isoformat()},
    ):
        assert add(db_client, **fields).status_code == 422
    for fields in (
        {"first_name": None},
        {"is_primary": None},
        {"created_at": now().isoformat()},
    ):
        assert (
            db_client.patch(
                f"/api/v1/contacts/{contact['id']}",
                headers=csrf(db_client),
                json=fields,
            ).status_code
            == 422
        )
    assert db_client.get(f"/api/v1/contacts/{uuid4()}").status_code == 404
    assert (
        db_client.patch(
            f"/api/v1/contacts/{uuid4()}", headers=csrf(db_client), json={}
        ).status_code
        == 404
    )
    assert db_client.get(f"/api/v1/clients/{uuid4()}/contacts").status_code == 404
    assert db_client.get("/api/v1/contacts?page_size=101").status_code == 422
    assert (
        db_client.get(f"/api/v1/clients/{parent}/contacts?page_size=0").status_code
        == 422
    )
    page = db_client.get("/api/v1/contacts?page=2&page_size=1").json()
    assert page["total"] == 1 and page["items"] == []


def test_archived_parent_and_noop(db_client, db_session, context):
    _, parent = context("admin")
    contact = add(db_client, client_id=parent).json()
    count = db_session.scalar(select(func.count()).select_from(AuditLog))
    assert (
        db_client.patch(
            f"/api/v1/contacts/{contact['id']}", headers=csrf(db_client), json={}
        ).status_code
        == 200
    )
    assert db_session.scalar(select(func.count()).select_from(AuditLog)) == count
    assert (
        db_client.post(
            f"/api/v1/clients/{parent}/archive", headers=csrf(db_client)
        ).status_code
        == 200
    )
    assert add(db_client, client_id=parent).status_code == 409
    assert (
        db_client.patch(
            f"/api/v1/contacts/{contact['id']}",
            headers=csrf(db_client),
            json={"first_name": "New"},
        ).status_code
        == 409
    )
    assert db_client.get(f"/api/v1/contacts/{contact['id']}").status_code == 200
    assert (
        db_client.post(
            f"/api/v1/contacts/{contact['id']}/archive", headers=csrf(db_client)
        ).status_code
        == 200
    )


def test_authentication_and_csrf(client, db_client, context):
    assert client.get("/api/v1/contacts").status_code == 401
    assert add(client).status_code == 401
    _, parent = context("admin")
    contact = add(db_client, client_id=parent).json()
    assert (
        db_client.post("/api/v1/contacts", json={"first_name": "Name"}).status_code
        == 403
    )
    assert (
        db_client.patch(
            f"/api/v1/contacts/{contact['id']}", json={"last_name": "Bad"}
        ).status_code
        == 403
    )
    assert (
        db_client.post(f"/api/v1/contacts/{contact['id']}/archive").status_code == 403
    )


def test_promotion_rollback_is_atomic(db_client, db_session, app, context, monkeypatch):
    from app.modules.clients import contact_repository

    _, parent = context("admin")
    old = add(db_client, client_id=parent, is_primary=True).json()
    target = add(db_client, client_id=parent).json()
    connection = db_session.connection()

    def request_db():
        with Session(
            bind=connection, join_transaction_mode="create_savepoint"
        ) as session:
            yield session

    app.dependency_overrides[get_db] = request_db
    original = contact_repository.audit

    def fail(*args, **kwargs):
        original(*args, **kwargs)
        args[0].flush()
        raise RuntimeError("simulated audit failure")

    monkeypatch.setattr(contact_repository, "audit", fail)
    count = db_session.scalar(select(func.count()).select_from(AuditLog))
    assert (
        db_client.patch(
            f"/api/v1/contacts/{target['id']}",
            headers=csrf(db_client),
            json={"is_primary": True},
        ).status_code
        == 500
    )
    assert db_session.get(Contact, old["id"]).is_primary is True
    assert db_session.get(Contact, target["id"]).is_primary is False
    assert db_session.scalar(select(func.count()).select_from(AuditLog)) == count
