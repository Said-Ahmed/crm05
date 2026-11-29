"""Dashboard orchestration and response assembly; money is aggregated only in SQL."""

from datetime import datetime, timezone
from app.core.permissions import check_roles
from app.modules.users.models import Role
from app.modules.invoices.workflow import business_zone
from app.modules.dashboard import repository as repo


def now():
    return datetime.now(timezone.utc)


def context(db, actor, filters):
    check_roles(actor, *Role)
    zone = business_zone(db)
    today = now().astimezone(zone).date()
    metadata = dict(
        **filters.model_dump(),
        timezone=zone.key,
        business_date=today,
        scope="personal" if actor.role == Role.SALES else "team",
    )
    return zone.key, today, metadata


def stat(rows, metric=None):
    matches = [r for r in rows if metric is None or r["metric"] == metric]
    values = [
        dict(currency=r["currency"], count=r["count"], amount=r["amount"])
        for r in matches
    ]
    return dict(
        count=sum(r["count"] for r in matches),
        by_currency=sorted(values, key=lambda r: r["currency"]),
    )


def deal_stats(rows):
    return {metric: stat(rows, metric) for metric in ("active", "won", "lost")}


def invoice_stats(rows):
    return {
        metric: stat(rows, "invoice_" + metric)
        for metric in ("issued", "paid", "overdue")
    }


def summary(db, actor, filters):
    zone, today, metadata = context(db, actor, filters)
    rows = repo.summary(db, actor, filters, zone, today)
    client_row = next(r for r in rows if r["metric"] == "clients")
    return dict(
        filters=metadata,
        clients=dict(total=client_row["count"], new=int(client_row["amount"])),
        deals=deal_stats(rows),
        invoices=invoice_stats(rows),
    )


def invoices(db, actor, filters):
    zone, today, metadata = context(db, actor, filters)
    return dict(
        filters=metadata,
        invoices=invoice_stats(repo.invoices(db, actor, filters, zone, today)),
    )


def stages(db, actor, filters):
    zone, _, metadata = context(db, actor, filters)
    groups = {}
    for row in repo.stages(db, actor, filters, zone):
        entry = groups.setdefault(
            row["stage_id"],
            dict(
                info={
                    key: row[key]
                    for key in (
                        "stage_id",
                        "stage_code",
                        "stage_name",
                        "position",
                        "is_won",
                        "is_lost",
                    )
                },
                rows=[],
            ),
        )
        entry["rows"].append(row)
    return dict(
        filters=metadata,
        items=[
            dict(**entry["info"], **stat(entry["rows"])) for entry in groups.values()
        ],
    )


def sales(db, actor, filters):
    check_roles(actor, Role.ADMIN, Role.MANAGER)
    zone, _, metadata = context(db, actor, filters)
    groups = {}
    for row in repo.sales(db, actor, filters, zone):
        entry = groups.setdefault(
            row["user_id"],
            dict(user_id=row["user_id"], full_name=row["full_name"], rows=[]),
        )
        entry["rows"].append(row)
    return dict(
        filters=metadata,
        items=[
            dict(
                user_id=entry["user_id"],
                full_name=entry["full_name"],
                **deal_stats(entry["rows"]),
            )
            for entry in groups.values()
        ],
    )


def revenue(db, actor, filters):
    zone, today, metadata = context(db, actor, filters)
    groups = {}
    for row in repo.revenue(db, actor, filters, zone, today):
        entry = groups.setdefault(
            (row["month"], row["currency"]),
            dict(
                month=row["month"], currency=row["currency"], won={}, issued={}, paid={}
            ),
        )
        entry[row["metric"]] = dict(count=row["count"], amount=row["amount"])
    return dict(filters=metadata, items=[groups[key] for key in sorted(groups)])
