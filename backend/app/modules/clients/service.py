from datetime import datetime, timezone
from app.core.exceptions import DomainError
from app.core.permissions import check_roles
from app.modules.clients.models import Client
from app.modules.clients.schemas import ClientResponse
from app.modules.clients import repository as repo
from app.modules.users.models import Role


def snapshot(client):
    return ClientResponse.model_validate(client).model_dump(mode="json")


def get_client(db, client_id, actor, lock=False):
    check_roles(actor, *Role)
    client = repo.get_client(db, client_id, lock=lock)
    if client is None:
        raise DomainError("NOT_FOUND", "Клиент не найден", 404)
    return client


def create_client(db, payload, actor):
    check_roles(actor, *Role)
    client = Client(**payload.model_dump(mode="json"), created_by=actor.id)
    repo.add_client(db, client)
    repo.add_audit(db, actor.id, "client.created", client.id, new=snapshot(client))
    db.commit()
    return client


def list_clients(db, page, page_size, actor):
    check_roles(actor, *Role)
    items, total = repo.list_clients(db, page, page_size)
    return dict(items=items, total=total, page=page, page_size=page_size)


def update_client(db, client_id, payload, actor):
    client = get_client(db, client_id, actor, lock=True)
    if client.archived_at is not None:
        raise DomainError("CLIENT_ARCHIVED", "Архивный клиент недоступен для редактирования", 409)
    changes = payload.model_dump(mode="json", exclude_unset=True)
    old = snapshot(client)
    changed = {key: value for key, value in changes.items() if getattr(client, key) != value}
    if not changed:
        return client
    for key, value in changed.items():
        setattr(client, key, value)
    db.flush()
    repo.add_audit(db, actor.id, "client.updated", client.id, old=old, new=snapshot(client))
    db.commit()
    return client


def archive_client(db, client_id, actor):
    check_roles(actor, Role.ADMIN, Role.MANAGER)
    client = get_client(db, client_id, actor, lock=True)
    if client.archived_at is not None:
        return client
    old = snapshot(client)
    client.status = "archived"
    client.archived_at = datetime.now(timezone.utc)
    db.flush()
    repo.add_audit(db, actor.id, "client.archived", client.id, old=old, new=snapshot(client))
    db.commit()
    return client
