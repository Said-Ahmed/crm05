from datetime import datetime, time, timezone
from sqlalchemy import func, select
from sqlalchemy.orm import joinedload
from app.core.permissions import ownership_filter
from app.modules.audit.models import AuditLog
from app.modules.clients.models import Client, Contact
from app.modules.deals.models import Deal, DealStage, DealStageHistory
from app.modules.users.models import User

DEAL_LABELS = (
    joinedload(Deal.client),
    joinedload(Deal.owner),
    joinedload(Deal.contact),
    joinedload(Deal.stage),
)


def get_deal(db, deal_id, actor, lock=False):
    query = (
        select(Deal)
        .options(*DEAL_LABELS)
        .where(Deal.id == deal_id, ownership_filter(actor, Deal.owner_user_id))
    )
    if lock:
        query = query.with_for_update(of=Deal).execution_options(populate_existing=True)
    return db.scalar(query)


def get_client(db, client_id):
    return db.scalar(
        select(Client)
        .where(Client.id == client_id)
        .with_for_update(read=True)
        .execution_options(populate_existing=True)
    )


def get_contact(db, contact_id):
    return db.scalar(
        select(Contact)
        .where(Contact.id == contact_id)
        .with_for_update(read=True)
        .execution_options(populate_existing=True)
    )


def get_owner(db, owner_id):
    return db.get(User, owner_id, populate_existing=True)


def get_stage(db, stage_id=None):
    condition = (
        DealStage.id == stage_id if stage_id is not None else DealStage.code == "new"
    )
    return db.scalar(
        select(DealStage)
        .where(condition)
        .with_for_update(read=True)
        .execution_options(populate_existing=True)
    )


def list_deals(
    db,
    actor,
    page,
    page_size,
    q=None,
    client_id=None,
    owner_user_id=None,
    stage_id=None,
    currency=None,
    date_from=None,
    date_to=None,
    amount_min=None,
    amount_max=None,
    sort_by="created_at",
    sort_order="desc",
):
    conditions = [ownership_filter(actor, Deal.owner_user_id)]
    if q and q.strip():
        term = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        conditions.append(Deal.title.ilike(f"%{term}%", escape="\\"))
    for column, value in (
        (Deal.client_id, client_id),
        (Deal.owner_user_id, owner_user_id),
        (Deal.stage_id, stage_id),
        (Deal.currency, currency),
    ):
        if value is not None:
            conditions.append(column == value)
    if date_from is not None:
        conditions.append(
            Deal.created_at >= datetime.combine(date_from, time.min, timezone.utc)
        )
    if date_to is not None:
        # Avoid overflowing date.max while retaining an inclusive UTC date filter.
        end = datetime.combine(date_to, time.max, timezone.utc)
        conditions.append(Deal.created_at <= end)
    if amount_min is not None:
        conditions.append(Deal.amount >= amount_min)
    if amount_max is not None:
        conditions.append(Deal.amount <= amount_max)
    columns = {
        c.name: c
        for c in (
            Deal.created_at,
            Deal.updated_at,
            Deal.title,
            Deal.amount,
            Deal.currency,
            Deal.expected_close_date,
        )
    }
    column = columns[sort_by]
    order = column.desc() if sort_order == "desc" else column.asc()
    total = db.scalar(select(func.count()).select_from(Deal).where(*conditions))
    items = db.scalars(
        select(Deal)
        .options(*DEAL_LABELS)
        .where(*conditions)
        .order_by(order.nulls_last(), Deal.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return items, total


def list_history(db, deal_id, actor, page, page_size):
    conditions = (
        DealStageHistory.deal_id == deal_id,
        ownership_filter(actor, Deal.owner_user_id),
    )
    total = db.scalar(
        select(func.count())
        .select_from(DealStageHistory)
        .join(Deal, Deal.id == DealStageHistory.deal_id)
        .where(*conditions)
    )
    items = db.scalars(
        select(DealStageHistory)
        .options(
            joinedload(DealStageHistory.actor),
            joinedload(DealStageHistory.previous_stage),
            joinedload(DealStageHistory.new_stage),
        )
        .join(Deal, Deal.id == DealStageHistory.deal_id)
        .where(*conditions)
        .order_by(DealStageHistory.changed_at, DealStageHistory.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return items, total


def audit(db, actor_id, action, deal_id, old=None, new=None):
    db.add(
        AuditLog(
            user_id=actor_id,
            action=action,
            entity_type="deal",
            entity_id=deal_id,
            old_values=old,
            new_values=new,
        )
    )


def add_history(db, deal, previous_stage_id, actor_id, timestamp, reason=None):
    db.add(
        DealStageHistory(
            deal_id=deal.id,
            previous_stage_id=previous_stage_id,
            new_stage_id=deal.stage_id,
            changed_by=actor_id,
            changed_at=timestamp,
            reason=reason,
        )
    )


def default_currency(db):
    from app.modules.settings.models import CompanySettings

    return db.scalar(
        select(CompanySettings.default_currency).where(CompanySettings.id == 1)
    )


def owner_options(db, page, page_size, q=None):
    conditions = [User.is_active]
    if q and q.strip():
        term = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        conditions.append(User.full_name.ilike(f"%{term}%", escape="\\"))
    total = db.scalar(select(func.count()).select_from(User).where(*conditions))
    rows = (
        db.execute(
            select(User.id, User.full_name)
            .where(*conditions)
            .order_by(User.full_name, User.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .mappings()
        .all()
    )
    return dict(
        items=[dict(row) for row in rows], total=total, page=page, page_size=page_size
    )


def expire_labels(db, deal):
    # FK assignments do not automatically expire already eager-loaded relations.
    db.expire(deal, ["client", "contact", "owner", "stage"])
