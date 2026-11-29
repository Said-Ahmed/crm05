from datetime import datetime, time, timezone
from sqlalchemy import select, func, or_
from app.core.permissions import ownership_filter
from app.modules.audit.models import AuditLog
from app.modules.deals.models import Deal
from app.modules.documents.models import Document


def scoped(actor):
    return (
        select(Document)
        .outerjoin(Deal, Deal.id == Document.deal_id)
        .where(ownership_filter(actor, Deal.owner_user_id))
    )


def get_document(db, document_id, actor, lock=False):
    query = scoped(actor).where(Document.id == document_id)
    if lock:
        query = query.with_for_update(of=Document).execution_options(
            populate_existing=True
        )
    return db.scalar(query)


def list_documents(
    db,
    actor,
    page,
    page_size,
    client_id=None,
    deal_id=None,
    q=None,
    document_type=None,
    created_from=None,
    created_to=None,
):
    query = scoped(actor)
    if client_id is not None:
        query = query.where(
            or_(Document.client_id == client_id, Deal.client_id == client_id)
        )
    if deal_id is not None:
        query = query.where(Document.deal_id == deal_id)
    if q and q.strip():
        term = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        query = query.where(Document.title.ilike(f"%{term}%", escape="\\"))
    if document_type is not None:
        query = query.where(Document.document_type == document_type)
    if created_from is not None:
        query = query.where(
            Document.created_at
            >= datetime.combine(created_from, time.min, timezone.utc)
        )
    if created_to is not None:
        query = query.where(
            Document.created_at <= datetime.combine(created_to, time.max, timezone.utc)
        )
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    items = db.scalars(
        query.order_by(Document.created_at.desc(), Document.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return dict(items=items, total=total, page=page, page_size=page_size)


def has_deal_documents(db, deal_id):
    return (
        db.scalar(select(Document.id).where(Document.deal_id == deal_id).limit(1))
        is not None
    )


def audit(db, actor, action, document, old=None, new=None):
    db.add(
        AuditLog(
            user_id=actor.id,
            action=action,
            entity_type="document",
            entity_id=document.id,
            old_values=old,
            new_values=new,
        )
    )
