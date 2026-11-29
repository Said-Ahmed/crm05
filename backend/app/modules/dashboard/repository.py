"""SQL aggregates: scope and filters precede grouping; no ORM item collections loaded."""

from sqlalchemy import Date, and_, case, cast, func, literal, select, union_all
from app.core.permissions import ownership_filter
from app.modules.clients.models import Client
from app.modules.deals.models import Deal, DealStage
from app.modules.invoices.models import Invoice
from app.modules.users.models import Role, User


def local_day(column, zone):
    return cast(func.timezone(zone, column), Date)


def period(column, filters):
    clauses = []
    if filters.date_from is not None:
        clauses.append(column >= filters.date_from)
    if filters.date_to is not None:
        clauses.append(column <= filters.date_to)
    return and_(literal(True), *clauses)


def deal_base(actor, filters, zone):
    active = and_(~DealStage.is_won, ~DealStage.is_lost)
    day = case(
        (active, local_day(Deal.created_at, zone)),
        else_=local_day(Deal.closed_at, zone),
    )
    conditions = [
        ownership_filter(actor, Deal.owner_user_id),
        Deal.archived_at.is_(None),
        period(day, filters),
    ]
    if filters.currency is not None:
        conditions.append(Deal.currency == filters.currency)
    return conditions


def invoice_base(actor, filters):
    conditions = [ownership_filter(actor, Deal.owner_user_id)]
    if filters.currency is not None:
        conditions.append(Invoice.currency == filters.currency)
    return conditions


def invoice_conditions(metric, filters, zone, today):
    if metric == "paid":
        return [
            Invoice.status == "paid",
            period(local_day(Invoice.paid_at, zone), filters),
        ]
    conditions = [Invoice.status == "issued", period(Invoice.issue_date, filters)]
    if metric == "overdue":
        conditions.extend([Invoice.due_date <= today, Invoice.paid_at.is_(None)])
    return conditions


def deal_metric():
    return case((DealStage.is_won, "won"), (DealStage.is_lost, "lost"), else_="active")


def deal_totals(actor, filters, zone):
    metric = deal_metric()
    return (
        select(
            metric.label("metric"),
            Deal.currency.label("currency"),
            func.count().label("count"),
            func.sum(Deal.amount).label("amount"),
        )
        .select_from(Deal)
        .join(DealStage, DealStage.id == Deal.stage_id)
        .where(*deal_base(actor, filters, zone))
        .group_by(metric, Deal.currency)
    )


def invoice_totals(actor, filters, zone, today):
    return union_all(
        *[
            select(
                literal("invoice_" + metric).label("metric"),
                Invoice.currency.label("currency"),
                func.count().label("count"),
                func.sum(Invoice.total).label("amount"),
            )
            .outerjoin(Deal, Deal.id == Invoice.deal_id)
            .where(
                *invoice_base(actor, filters),
                *invoice_conditions(metric, filters, zone, today),
            )
            .group_by(Invoice.currency)
            for metric in ("issued", "paid", "overdue")
        ]
    )


def clients(actor, filters, zone):
    conditions = [Client.archived_at.is_(None)]
    if actor.role == Role.SALES:
        # EXISTS avoids multiplying clients having several owned deals.
        conditions.append(
            select(Deal.id)
            .where(
                Deal.client_id == Client.id,
                Deal.owner_user_id == actor.id,
                Deal.archived_at.is_(None),
            )
            .exists()
        )
    return select(
        func.count().label("total"),
        func.count()
        .filter(period(local_day(Client.created_at, zone), filters))
        .label("new"),
    ).where(*conditions)


def summary(db, actor, filters, zone, today):
    client_counts = clients(actor, filters, zone).subquery()
    # A single SQL statement gives all KPI the same PostgreSQL statement snapshot.
    client_metrics = select(
        literal("clients").label("metric"),
        literal(None).label("currency"),
        client_counts.c.total.label("count"),
        client_counts.c.new.label("amount"),
    )
    return (
        db.execute(
            union_all(
                client_metrics,
                deal_totals(actor, filters, zone),
                invoice_totals(actor, filters, zone, today),
            )
        )
        .mappings()
        .all()
    )


def invoices(db, actor, filters, zone, today):
    return db.execute(invoice_totals(actor, filters, zone, today)).mappings().all()


def stages(db, actor, filters, zone):
    return (
        db.execute(
            select(
                DealStage.id.label("stage_id"),
                DealStage.code.label("stage_code"),
                DealStage.name.label("stage_name"),
                DealStage.position,
                DealStage.is_won,
                DealStage.is_lost,
                Deal.currency,
                func.count().label("count"),
                func.sum(Deal.amount).label("amount"),
            )
            .select_from(DealStage)
            .join(Deal, Deal.stage_id == DealStage.id)
            .where(*deal_base(actor, filters, zone))
            .group_by(DealStage.id, Deal.currency)
            .order_by(DealStage.position, DealStage.id, Deal.currency)
        )
        .mappings()
        .all()
    )


def sales(db, actor, filters, zone):
    metric = deal_metric()
    return (
        db.execute(
            select(
                User.id.label("user_id"),
                User.full_name,
                metric.label("metric"),
                Deal.currency,
                func.count().label("count"),
                func.sum(Deal.amount).label("amount"),
            )
            .select_from(User)
            .join(Deal, Deal.owner_user_id == User.id)
            .join(DealStage, Deal.stage_id == DealStage.id)
            .where(*deal_base(actor, filters, zone))
            .group_by(User.id, metric, Deal.currency)
            .order_by(User.full_name, User.id, metric, Deal.currency)
        )
        .mappings()
        .all()
    )


def revenue(db, actor, filters, zone, today):
    won_month = cast(
        func.date_trunc("month", func.timezone(zone, Deal.closed_at)), Date
    )
    queries = [
        select(
            literal("won").label("metric"),
            won_month.label("month"),
            Deal.currency,
            func.count().label("count"),
            func.sum(Deal.amount).label("amount"),
        )
        .select_from(Deal)
        .join(DealStage, DealStage.id == Deal.stage_id)
        .where(*deal_base(actor, filters, zone), DealStage.is_won)
        .group_by(won_month, Deal.currency)
    ]
    for metric in ("issued", "paid"):
        event = (
            local_day(Invoice.paid_at, zone) if metric == "paid" else Invoice.issue_date
        )
        month = cast(func.date_trunc("month", event), Date)
        queries.append(
            select(
                literal(metric).label("metric"),
                month.label("month"),
                Invoice.currency,
                func.count().label("count"),
                func.sum(Invoice.total).label("amount"),
            )
            .outerjoin(Deal, Deal.id == Invoice.deal_id)
            .where(
                *invoice_base(actor, filters),
                *invoice_conditions(metric, filters, zone, today),
            )
            .group_by(month, Invoice.currency)
        )
    return db.execute(union_all(*queries)).mappings().all()
