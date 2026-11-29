from sqlalchemy import select, func
from app.core.permissions import ownership_filter
from app.modules.audit.models import AuditLog
from app.modules.deals.models import Deal
from app.modules.documents.models import Document
from app.modules.contracts.models import Contract


def scoped(actor):
    # Use the underlying file's persisted context as the permission source.
    return (
        select(Contract)
        .join(Document, Document.id == Contract.document_id)
        .outerjoin(Deal, Deal.id == Document.deal_id)
        .where(ownership_filter(actor, Deal.owner_user_id))
    )


def get_contract(db, contract_id, actor, lock=False):
    query = scoped(actor).where(Contract.id == contract_id)
    if lock:
        query = query.with_for_update(of=Contract).execution_options(
            populate_existing=True
        )
    return db.scalar(query)


def for_document(db, document_id):
    return db.scalar(select(Contract.id).where(Contract.document_id == document_id))


def list_contracts(
    db, actor, page, page_size, client_id=None, deal_id=None, document_id=None
):
    query = scoped(actor)
    if client_id is not None:
        query = query.where(Contract.client_id == client_id)
    if deal_id is not None:
        query = query.where(Contract.deal_id == deal_id)
    if document_id is not None:
        query = query.where(Contract.document_id == document_id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(
        query.order_by(Contract.created_at.desc(), Contract.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return dict(items=rows, total=total, page=page, page_size=page_size)


def audit(db, actor, action, contract, old=None, new=None):
    db.add(
        AuditLog(
            user_id=actor.id,
            action=action,
            entity_type="contract",
            entity_id=contract.id,
            old_values=old,
            new_values=new,
        )
    )
