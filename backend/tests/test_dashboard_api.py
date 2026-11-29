from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import event, update
from app.modules.clients.models import Client
from app.modules.deals.models import Deal
from app.modules.invoices.models import Invoice
from app.modules.settings.models import CompanySettings
from app.modules.dashboard import service
from test_deal_api import api

PATHS = ("summary", "deals-by-stage", "sales-by-users", "revenue", "invoices")
PERIOD = "?date_from=2026-02-01&date_to=2026-02-01"


def utc(value):
    return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)


@pytest.fixture
def dashboard(api, monkeypatch):
    db = api["db"]
    data = api["data"]
    db.get(CompanySettings, 1).timezone = "Europe/Moscow"
    monkeypatch.setattr(service, "now", lambda: utc("2026-02-01T21:00:00"))
    data["client"].created_at = utc("2026-01-31T21:00:00")
    data["other"].created_at = utc("2025-01-01T00:00:00")
    orphan = Client(
        client_type="company",
        display_name="No deals",
        created_by=data["admin"].id,
        created_at=utc("2026-02-01T00:00:00"),
    )
    archived = Client(
        client_type="company",
        display_name="Archived",
        created_by=data["admin"].id,
        status="archived",
        archived_at=utc("2026-02-01T00:00:00"),
        created_at=utc("2026-02-01T00:00:00"),
    )
    db.add_all([orphan, archived])
    db.flush()
    deals = {}

    def deal(
        key,
        code="new",
        amount="0",
        currency="RUB",
        foreign=False,
        client=None,
        **changes,
    ):
        deals[key] = data["make"](
            stage_id=api["stage"](code),
            amount=Decimal(amount),
            currency=currency,
            owner_user_id=api["actors"]["other" if foreign else "sales"].id,
            client_id=(client or data["client"]).id,
            created_at=utc("2026-02-01T00:00:00"),
            **changes,
        )
        return deals[key]

    active = deal("active", amount="100.01")
    active.created_at = utc("2026-01-31T21:00:00")
    deal("won", "won", "0.02", closed_at=utc("2026-02-01T20:59:59"))
    deals["won"].created_at = utc("2025-01-01T00:00:00")
    deal(
        "lost",
        "lost",
        "30.03",
        "EUR",
        client=data["other"],
        closed_at=utc("2026-02-01T21:00:00"),
    )
    deal("eur", amount="10.04", currency="EUR").created_at = utc("2026-02-01T21:00:00")
    deal(
        "foreign_won",
        "won",
        "500.00",
        "USD",
        True,
        closed_at=utc("2026-02-01T20:59:59"),
    )
    deal("foreign_active", amount="200.00", foreign=True)
    deal(
        "archived",
        "won",
        "1000.00",
        archived_at=utc("2026-02-01T12:00:00"),
        closed_at=utc("2026-02-01T10:00:00"),
    )
    invoices = {}

    def invoice(
        key,
        status,
        total,
        currency="RUB",
        related="active",
        due=None,
        issue="2026-02-01",
        paid=None,
    ):
        record = Invoice(
            client_id=data["client"].id,
            deal_id=deals[related].id if related else None,
            created_by=data["admin"].id,
            status=status,
            total=Decimal(total),
            currency=currency,
            invoice_number=None if status == "draft" else str(uuid4()),
            due_date=date.fromisoformat(due) if due else None,
            issue_date=None if status == "draft" else date.fromisoformat(issue),
            issued_at=None if status == "draft" else utc("2026-01-31T00:00:00"),
            paid_at=utc(paid) if paid else None,
            created_at=utc("2025-01-01T00:00:00"),
        )
        db.add(record)
        db.flush()
        invoices[key] = record

    invoice("issued", "issued", "11.11", due="2026-02-01")
    invoice(
        "paid_eur",
        "paid",
        "22.22",
        "EUR",
        "archived",
        paid="2026-02-01T21:00:00",
        issue="2026-01-31",
    )
    invoice("paid_rub", "paid", "0.03", paid="2026-02-01T20:59:59", issue="2025-01-01")
    invoice("cancelled", "cancelled", "999.00")
    invoice("draft", "draft", "555.00")
    invoice(
        "foreign_issued", "issued", "44.44", related="foreign_active", due="2026-02-02"
    )
    invoice(
        "foreign_paid",
        "paid",
        "55.55",
        "USD",
        "foreign_won",
        paid="2026-02-01T20:59:59",
    )
    invoice("standalone", "issued", "66.66", "EUR", None, due="2026-02-03")
    db.flush()
    api.update(deals=deals, invoices=invoices, orphan=orphan)
    return api


def get(api, path="summary", query=PERIOD, role="admin"):
    api["login"](role)
    response = api["client"].get("/api/v1/dashboard/" + path + query)
    assert response.status_code == 200, response.text
    return response.json()


def amounts(stat):
    return {r["currency"]: (r["count"], r["amount"]) for r in stat["by_currency"]}


def test_summary_exact_values_current_status_and_event_dates(dashboard):
    row = get(dashboard)
    assert row["filters"] == dict(
        date_from="2026-02-01",
        date_to="2026-02-01",
        currency=None,
        timezone="Europe/Moscow",
        business_date="2026-02-02",
        scope="team",
    )
    assert row["clients"] == {"total": 3, "new": 2}
    assert amounts(row["deals"]["active"]) == {"RUB": (2, "300.01")}
    assert amounts(row["deals"]["won"]) == {"RUB": (1, "0.02"), "USD": (1, "500.00")}
    assert row["deals"]["lost"] == {"count": 0, "by_currency": []}
    assert amounts(row["invoices"]["issued"]) == {
        "EUR": (1, "66.66"),
        "RUB": (2, "55.55"),
    }
    assert amounts(row["invoices"]["paid"]) == {"RUB": (1, "0.03"), "USD": (1, "55.55")}
    assert amounts(row["invoices"]["overdue"]) == {"RUB": (2, "55.55")}


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
def test_summary_reconciles_with_detailed_endpoints(dashboard, role):
    summary = get(dashboard, role=role)
    invoices = get(dashboard, "invoices", role=role)
    assert invoices["invoices"] == summary["invoices"]
    stages = get(dashboard, "deals-by-stage", role=role)["items"]
    assert sum(r["count"] for r in stages) == sum(
        summary["deals"][k]["count"] for k in ("active", "won", "lost")
    )
    revenue = get(dashboard, "revenue", role=role)["items"]
    for metric, source in [
        ("won", summary["deals"]),
        ("issued", summary["invoices"]),
        ("paid", summary["invoices"]),
    ]:
        assert {
            r["currency"]: (r[metric]["count"], r[metric]["amount"])
            for r in revenue
            if r[metric]["count"]
        } == amounts(source[metric])


def test_sales_scope_applies_to_all_metrics_and_distinct_clients(dashboard):
    row = get(dashboard, role="sales")
    assert row["filters"]["scope"] == "personal"
    assert row["clients"] == {"total": 2, "new": 1}
    assert amounts(row["deals"]["active"]) == {"RUB": (1, "100.01")}
    assert amounts(row["deals"]["won"]) == {"RUB": (1, "0.02")}
    assert amounts(row["invoices"]["issued"]) == {"RUB": (1, "11.11")}
    assert amounts(row["invoices"]["paid"]) == {"RUB": (1, "0.03")}
    assert amounts(row["invoices"]["overdue"]) == {"RUB": (1, "11.11")}
    dashboard["login"]("sales")
    assert (
        dashboard["client"].get("/api/v1/dashboard/sales-by-users").status_code == 403
    )


@pytest.mark.parametrize("role", ["admin", "manager"])
def test_sales_by_users_has_current_owner_and_no_cross_currency_sum(dashboard, role):
    rows = get(dashboard, "sales-by-users", role=role)["items"]
    by_id = {r["user_id"]: r for r in rows}
    own = by_id[str(dashboard["actors"]["sales"].id)]
    assert amounts(own["active"]) == {"RUB": (1, "100.01")}
    assert amounts(own["won"]) == {"RUB": (1, "0.02")}
    assert amounts(by_id[str(dashboard["actors"]["other"].id)]["won"]) == {
        "USD": (1, "500.00")
    }


def test_currency_filter_and_all_time_separate_currencies(dashboard):
    row = get(dashboard, query="?currency=EUR")
    assert row["clients"] == {"total": 3, "new": 3}  # Currency does not filter clients.
    assert amounts(row["deals"]["active"]) == {"EUR": (1, "10.04")}
    assert amounts(row["deals"]["lost"]) == {"EUR": (1, "30.03")}
    assert amounts(row["invoices"]["paid"]) == {"EUR": (1, "22.22")}
    assert get(dashboard, query="")["invoices"]["paid"]["count"] == 3


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize(
    "query",
    [
        "?date_from=2026-03-01&date_to=2026-02-01",
        "?date_from=bad",
        "?currency=GBP",
        "?currency=rub",
        "?owner_user_id=anything",
        "?scope=team",
    ],
)
def test_invalid_filters_cannot_expand_scope(dashboard, path, query):
    dashboard["login"]("admin")
    assert (
        dashboard["client"].get("/api/v1/dashboard/" + path + query).status_code == 422
    )


@pytest.mark.parametrize("path", PATHS)
def test_requires_authentication(client, path):
    assert client.get("/api/v1/dashboard/" + path).status_code == 401


def test_settings_required_without_silent_utc_fallback(dashboard):
    dashboard["db"].get(CompanySettings, 1).timezone = None
    dashboard["db"].flush()
    dashboard["login"]("admin")
    response = dashboard["client"].get("/api/v1/dashboard/summary")
    assert (
        response.status_code == 409
        and response.json()["error"]["code"] == "COMPANY_NOT_CONFIGURED"
    )


def test_empty_personal_scope_has_no_data_leak(dashboard):
    dashboard["db"].execute(
        update(Deal)
        .where(Deal.owner_user_id == dashboard["actors"]["sales"].id)
        .values(owner_user_id=dashboard["actors"]["admin"].id)
    )
    row = get(dashboard, role="sales")
    assert row["clients"] == {"total": 0, "new": 0}
    assert all(
        s == {"count": 0, "by_currency": []}
        for group in ("deals", "invoices")
        for s in row[group].values()
    )
    assert get(dashboard, "deals-by-stage", role="sales")["items"] == []
    assert get(dashboard, "revenue", role="sales")["items"] == []


def test_overdue_cutoff_is_inclusive_and_company_timezone(dashboard, monkeypatch):
    monkeypatch.setattr(service, "now", lambda: utc("2026-02-01T20:59:59"))
    row = get(dashboard)
    assert row["filters"]["business_date"] == "2026-02-01"
    assert amounts(row["invoices"]["overdue"]) == {"RUB": (1, "11.11")}


def test_monthly_buckets_use_business_timezone_and_payment_event(dashboard):
    rows = get(dashboard, "revenue", query="")["items"]
    assert {r["month"] for r in rows} == {"2026-02-01"}
    eur = next(r for r in rows if r["currency"] == "EUR")
    assert eur["paid"] == {"count": 1, "amount": "22.22"}
    assert eur["issued"] == {"count": 1, "amount": "66.66"}


def test_sum_exceeds_single_entity_limit_and_does_not_round_via_float(dashboard):
    for _ in range(3):
        dashboard["data"]["make"](
            amount=Decimal("9999999999999.99"), created_at=utc("2026-02-01T00:00:00")
        )
    dashboard["db"].flush()
    active = get(dashboard, role="sales")["deals"]["active"]
    assert amounts(active) == {"RUB": (4, "30000000000099.98")}


@pytest.mark.parametrize("path", PATHS)
def test_queries_are_bounded_and_read_only(dashboard, path):
    from app.modules.dashboard.schemas import DashboardFilters

    methods = {
        "summary": service.summary,
        "deals-by-stage": service.stages,
        "sales-by-users": service.sales,
        "revenue": service.revenue,
        "invoices": service.invoices,
    }
    statements = []
    connection = dashboard["db"].connection()

    def capture(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(connection, "before_cursor_execute", capture)
    try:
        methods[path](dashboard["db"], dashboard["actors"]["admin"], DashboardFilters())
    finally:
        event.remove(connection, "before_cursor_execute", capture)
    assert (
        len(statements) == 2
    )  # Settings plus one statement snapshot, independent of record/item count.
    assert all(s.lstrip().upper().startswith("SELECT") for s in statements)
    assert not any("invoice_items" in s for s in statements)


def test_dst_transition_and_inclusive_local_day(dashboard):
    db = dashboard["db"]
    db.get(CompanySettings, 1).timezone = "America/New_York"
    row = dashboard["deals"]["active"]
    for instant, expected in [
        ("2026-03-08T04:59:59", 0),
        ("2026-03-08T05:00:00", 1),
        ("2026-03-09T03:59:59.999999", 1),
        ("2026-03-09T04:00:00", 0),
    ]:
        row.created_at = utc(instant)
        db.flush()
        result = get(
            dashboard, query="?date_from=2026-03-08&date_to=2026-03-08", role="sales"
        )
        assert result["deals"]["active"]["count"] == expected


@pytest.mark.parametrize("query", ["?date_from=2026-02-02", "?date_to=2026-02-01"])
def test_open_period_bounds(dashboard, query):
    result = get(dashboard, query=query, role="sales")
    if "date_from" in query:
        assert amounts(result["deals"]["active"]) == {"EUR": (1, "10.04")}
        assert amounts(result["invoices"]["paid"]) == {"EUR": (1, "22.22")}
    else:
        assert amounts(result["deals"]["active"]) == {"RUB": (1, "100.01")}
        assert amounts(result["invoices"]["paid"]) == {"RUB": (1, "0.03")}


def test_revenue_groups_months_by_event_not_creation(dashboard):
    invoice = dashboard["invoices"]["issued"]
    invoice.issue_date = date(2026, 1, 31)
    dashboard["db"].flush()
    result = get(dashboard, "revenue", query="", role="sales")["items"]
    jan = next(r for r in result if r["month"] == "2026-01-01")
    assert (
        jan["issued"] == {"count": 1, "amount": "11.11"} and jan["paid"]["count"] == 0
    )
    feb = next(
        r for r in result if r["month"] == "2026-02-01" and r["currency"] == "RUB"
    )
    assert feb["paid"] == {"count": 1, "amount": "0.03"} and feb["issued"]["count"] == 0


@pytest.mark.parametrize("path", PATHS)
def test_inactive_session_is_rejected(dashboard, path):
    dashboard["login"]("admin")
    dashboard["actors"]["admin"].is_active = False
    dashboard["db"].flush()
    assert dashboard["client"].get("/api/v1/dashboard/" + path).status_code == 401
