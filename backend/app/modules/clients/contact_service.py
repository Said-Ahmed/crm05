from datetime import datetime, timezone
from app.core.exceptions import DomainError
from app.core.permissions import check_roles
from app.modules.clients import contact_repository as repo
from app.modules.clients.models import Contact
from app.modules.clients.schemas import ContactResponse
from app.modules.users.models import Role


def snapshot(contact):
    return ContactResponse.model_validate(contact).model_dump(mode="json")


def get_contact(db, contact_id, actor, lock=False):
    check_roles(actor, *Role)
    contact = repo.get_contact(db, contact_id, lock)
    if contact is None:
        raise DomainError("NOT_FOUND", "Контакт не найден", 404)
    return contact


def check_parent(db, client_id, lock=False, editable=False):
    if client_id is None:
        return
    client = repo.get_client(db, client_id, lock)
    if client is None:
        raise DomainError("NOT_FOUND", "Клиент не найден", 404)
    if editable and client.archived_at is not None:
        raise DomainError(
            "CLIENT_ARCHIVED", "Архивный клиент недоступен для редактирования", 409
        )


def demote_primary(db, client_id, actor, exclude_id=None):
    if client_id is None:
        return
    for previous in repo.current_primary(db, client_id, exclude_id):
        old = snapshot(previous)
        previous.is_primary = False
        db.flush()
        repo.audit(
            db,
            actor.id,
            "contact.primary_changed",
            previous.id,
            old,
            snapshot(previous),
        )


def create_contact(db, payload, actor):
    check_roles(actor, *Role)
    repo.serialize_changes(db)
    check_parent(db, payload.client_id, lock=True, editable=True)
    if payload.is_primary:
        demote_primary(db, payload.client_id, actor)
    contact = Contact(**payload.model_dump())
    repo.add_contact(db, contact)
    repo.audit(db, actor.id, "contact.created", contact.id, new=snapshot(contact))
    db.commit()
    return contact


def update_contact(db, contact_id, payload, actor):
    check_roles(actor, *Role)
    repo.serialize_changes(db)
    contact = get_contact(db, contact_id, actor)
    changes = payload.model_dump(exclude_unset=True)
    target_client = changes.get("client_id", contact.client_id)
    # Same parent locks as client archival; deterministic order when transferring.
    for parent_id in sorted(
        {pid for pid in (contact.client_id, target_client) if pid}, key=str
    ):
        check_parent(db, parent_id, lock=True, editable=True)
    contact = get_contact(db, contact_id, actor, lock=True)
    if contact.archived_at is not None:
        raise DomainError(
            "CONTACT_ARCHIVED", "Архивный контакт недоступен для редактирования", 409
        )
    changed = {
        key: value for key, value in changes.items() if getattr(contact, key) != value
    }
    if not changed:
        return contact
    if target_client != contact.client_id and repo.contact_has_deals(db, contact.id):
        raise DomainError(
            "CONTACT_IN_USE",
            "Нельзя перенести или отвязать контакт, связанный со сделкой",
            409,
        )
    old = snapshot(contact)
    if changes.get("is_primary", contact.is_primary):
        demote_primary(db, target_client, actor, contact.id)
    for key, value in changed.items():
        setattr(contact, key, value)
    db.flush()
    repo.audit(db, actor.id, "contact.updated", contact.id, old, snapshot(contact))
    db.commit()
    return contact


def archive_contact(db, contact_id, actor):
    check_roles(actor, Role.ADMIN, Role.MANAGER)
    repo.serialize_changes(db)
    contact = get_contact(db, contact_id, actor)
    check_parent(db, contact.client_id, lock=True)
    contact = get_contact(db, contact_id, actor, lock=True)
    if contact.archived_at is not None:
        return contact
    old = snapshot(contact)
    contact.archived_at = datetime.now(timezone.utc)
    contact.is_primary = False
    db.flush()
    repo.audit(db, actor.id, "contact.archived", contact.id, old, snapshot(contact))
    db.commit()
    return contact


def list_contacts(db, page, page_size, actor, client_id=None, q=None):
    check_roles(actor, *Role)
    check_parent(db, client_id)
    return repo.list_contacts(db, page, page_size, client_id, q)
