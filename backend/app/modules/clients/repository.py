from sqlalchemy import func, select
from app.modules.audit.models import AuditLog
from app.modules.clients.models import Client


def get_client(db, client_id, lock=False):
    query = select(Client).where(Client.id == client_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    return db.scalar(query)


def list_clients(db, page, page_size):
    total = db.scalar(select(func.count()).select_from(Client))
    items = db.scalars(select(Client).order_by(Client.created_at, Client.id)
                       .offset((page - 1) * page_size).limit(page_size)).all()
    return items, total


def add_client(db, client):
    db.add(client)
    db.flush()


def add_audit(db, actor_id, action, client_id, old=None, new=None):
    db.add(AuditLog(user_id=actor_id, action=action, entity_type="client",
                    entity_id=client_id, old_values=old, new_values=new))
