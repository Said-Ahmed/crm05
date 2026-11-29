from sqlalchemy import func, or_, select, text
from app.modules.clients.models import Client, Contact
from app.modules.audit.models import AuditLog


def serialize_changes(db):
    db.execute(text("SELECT pg_advisory_xact_lock(67069)"))


def get_contact(db, contact_id, lock=False):
    query = select(Contact).where(Contact.id == contact_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    return db.scalar(query)


def get_client(db, client_id, lock=False):
    query = select(Client).where(Client.id == client_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    return db.scalar(query)


def current_primary(db, client_id, exclude_id=None):
    query = select(Contact).where(
        Contact.client_id == client_id,
        Contact.is_primary,
        Contact.archived_at.is_(None),
    )
    if exclude_id:
        query = query.where(Contact.id != exclude_id)
    return db.scalars(query.with_for_update()).all()


def list_contacts(db, page, page_size, client_id=None, q=None):
    conditions = []
    if client_id:
        conditions.append(Contact.client_id == client_id)
    if q and q.strip():
        term = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        conditions.append(
            or_(
                *(
                    column.ilike(f"%{term}%", escape="\\")
                    for column in (
                        Contact.first_name,
                        Contact.last_name,
                        Contact.phone,
                        Contact.email,
                    )
                )
            )
        )
    total = db.scalar(select(func.count()).select_from(Contact).where(*conditions))
    items = db.scalars(
        select(Contact)
        .where(*conditions)
        .order_by(Contact.created_at, Contact.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return dict(items=items, total=total, page=page, page_size=page_size)


def add_contact(db, contact):
    db.add(contact)
    db.flush()


def audit(db, actor_id, action, contact_id, old=None, new=None):
    db.add(
        AuditLog(
            user_id=actor_id,
            action=action,
            entity_type="contact",
            entity_id=contact_id,
            old_values=old,
            new_values=new,
        )
    )


def contact_has_deals(db, contact_id):
    from app.modules.deals.models import Deal

    return (
        db.scalar(select(Deal.id).where(Deal.contact_id == contact_id).limit(1))
        is not None
    )
