from datetime import datetime, time, timezone
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from app.core.permissions import ownership_filter
from app.modules.audit.models import AuditLog
from app.modules.deals.models import Deal
from app.modules.invoices.models import Invoice


def scoped(actor):
    return (
        select(Invoice)
        .outerjoin(Deal, Deal.id == Invoice.deal_id)
        .where(ownership_filter(actor, Deal.owner_user_id))
    )


def get_invoice(db, invoice_id, actor, lock=False):
    query = (
        scoped(actor)
        .where(Invoice.id == invoice_id)
        .options(selectinload(Invoice.items))
    )
    if lock:
        query = query.with_for_update(of=Invoice).execution_options(
            populate_existing=True
        )
    return db.scalar(query)


def page(db, query, page, page_size):
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(
        query.options(selectinload(Invoice.items))
        .order_by(Invoice.created_at.desc(), Invoice.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return dict(items=rows, total=total, page=page, page_size=page_size)


def list_invoices(
    db,
    actor,
    page_number,
    page_size,
    client_id=None,
    deal_id=None,
    status=None,
    currency=None,
    date_from=None,
    date_to=None,
    business_date=None,
):
    query = scoped(actor)
    if client_id is not None:
        query = query.where(Invoice.client_id == client_id)
    if deal_id is not None:
        query = query.where(Invoice.deal_id == deal_id)
    if status == "overdue":
        query = query.where(
            Invoice.status == "issued",
            Invoice.due_date <= business_date,
            Invoice.paid_at.is_(None),
        )
    elif status is not None:
        query = query.where(Invoice.status == status)
    if currency is not None:
        query = query.where(Invoice.currency == currency)
    if date_from is not None:
        query = query.where(
            Invoice.created_at >= datetime.combine(date_from, time.min, timezone.utc)
        )
    if date_to is not None:
        query = query.where(
            Invoice.created_at <= datetime.combine(date_to, time.max, timezone.utc)
        )
    return page(db, query, page_number, page_size)


def has_deal_invoices(db, deal_id):
    return (
        db.scalar(select(Invoice.id).where(Invoice.deal_id == deal_id).limit(1))
        is not None
    )


def audit(db, actor, action, invoice, old=None, new=None):
    db.add(
        AuditLog(
            user_id=actor.id,
            action=action,
            entity_type="invoice",
            entity_id=invoice.id,
            old_values=old,
            new_values=new,
            created_at=datetime.now(timezone.utc),
        )
    )


def pdf_document(db, invoice_id):
    from app.modules.documents.models import Document

    return db.scalar(
        select(Document).where(
            Document.invoice_id == invoice_id, Document.document_type == "invoice"
        )
    )


def billing_client(db, client_id):
    from app.modules.clients.models import Client

    return db.scalar(
        select(Client)
        .where(Client.id == client_id)
        .with_for_update(read=True)
        .execution_options(populate_existing=True)
    )


def history(db, invoice_id, page_number, page_size):
    from app.modules.users.models import User

    conditions = (AuditLog.entity_type == "invoice", AuditLog.entity_id == invoice_id)
    total = db.scalar(select(func.count()).select_from(AuditLog).where(*conditions))
    records = db.execute(
        select(AuditLog, User.full_name)
        .outerjoin(User, User.id == AuditLog.user_id)
        .where(*conditions)
        .order_by(AuditLog.created_at, AuditLog.id)
        .offset((page_number - 1) * page_size)
        .limit(page_size)
    ).all()
    return dict(
        items=[
            dict(
                id=entry.id,
                action=entry.action,
                actor_name=name,
                changed_at=entry.created_at,
                previous_status=(entry.old_values or {}).get("status"),
                new_status=(entry.new_values or {}).get("status"),
                cancel_reason=(entry.new_values or {}).get("cancel_reason"),
            )
            for entry, name in records
        ],
        total=total,
        page=page_number,
        page_size=page_size,
    )
