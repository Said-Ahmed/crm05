from decimal import Decimal
from uuid import uuid4
import pytest
from sqlalchemy import select, func, update
from app.modules.invoices.models import Invoice, InvoiceItem
from app.modules.audit.models import AuditLog
from app.modules.settings.models import CompanySettings
from app.modules.deals.models import Deal
from test_document_api import api


def count(api, action):
    return api["db"].scalar(
        select(func.count()).select_from(AuditLog).where(AuditLog.action == action)
    )


def create(api, role="sales", from_deal=False, **changes):
    payload = dict(
        client_id=str(api["data"]["client"].id),
        deal_id=str(api["own"].id),
        items=[
            dict(description=" Строка ", quantity="0.500", unit_price="0.01"),
            dict(description="Вторая", quantity="0.500", unit_price="0.01"),
        ],
    )
    payload.update(changes)
    url = "/api/v1/invoices"
    if from_deal:
        payload.pop("client_id", None)
        payload.pop("deal_id", None)
        url += "/from-deal/" + str(api["own"].id)
    return api["client"].post(url, json=payload, headers=api["login"](role))


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
def test_draft_rounding_detail_and_lists(api, role):
    r = create(api, role)
    assert r.status_code == 201, r.text
    row = r.json()
    url = "/api/v1/invoices/" + row["id"]
    assert (
        row["total"] == "0.02" and row["currency"] == "RUB" and row["status"] == "draft"
    )
    assert row["invoice_number"] is None and row["billing_snapshot"] is None
    assert [i["line_total"] for i in row["items"]] == ["0.01", "0.01"]
    assert (
        row["items"][0]["quantity"] == "0.500"
        and row["items"][0]["unit_price"] == "0.01"
    )
    assert row["items"][0]["description"] == "Строка"
    assert api["client"].get(url).json() == row
    for path in (
        "/invoices",
        f"/clients/{api['data']['client'].id}/invoices",
        f"/deals/{api['own'].id}/invoices",
    ):
        result = api["client"].get("/api/v1" + path + "?page_size=1").json()
        assert result["total"] == 1 and result["items"][0]["id"] == row["id"]
    assert count(api, "invoice.created") == 1


def test_defaults_from_company_deal_and_explicit_currency(api):
    api["db"].execute(update(CompanySettings).values(default_currency="USD"))
    api["db"].execute(
        update(Deal).where(Deal.id == api["own"].id).values(currency="EUR")
    )
    assert create(api, "admin", deal_id=None).json()["currency"] == "USD"
    assert create(api, from_deal=True).json()["currency"] == "EUR"
    assert create(api).json()["currency"] == "EUR"
    row = create(api, from_deal=True, currency="RUB").json()
    assert row["currency"] == "RUB"
    api["db"].execute(
        update(Deal).where(Deal.id == api["own"].id).values(currency="USD")
    )
    assert (
        api["client"].get("/api/v1/invoices/" + row["id"]).json()["currency"] == "RUB"
    )


def test_patch_replace_items_null_noop_and_exact_large_money(api):
    row = create(api).json()
    url = "/api/v1/invoices/" + row["id"]
    h = api["login"]()
    assert api["client"].patch(url, json={}, headers=h).json() == row
    inputs = [
        dict(
            description=i["description"],
            quantity=i["quantity"],
            unit_price=i["unit_price"],
        )
        for i in row["items"]
    ]
    assert api["client"].patch(url, json={"items": inputs}, headers=h).json() == row
    assert count(api, "invoice.updated") == 0
    changes = dict(
        currency="EUR",
        notes=" New ",
        due_date="2026-12-01",
        items=[dict(description="Exact", quantity="1", unit_price="9999999999999.99")],
    )
    r = api["client"].patch(url, json=changes, headers=h)
    assert r.status_code == 200, r.text
    assert (
        r.json()["total"] == "9999999999999.99"
        and r.json()["items"][0]["quantity"] == "1.000"
    )
    assert r.json()["notes"] == "New" and r.json()["currency"] == "EUR"
    assert (
        api["db"].scalar(
            select(func.count())
            .select_from(InvoiceItem)
            .where(InvoiceItem.invoice_id == row["id"])
        )
        == 1
    )
    r = api["client"].patch(
        url, json={"notes": None, "due_date": None, "items": []}, headers=h
    )
    assert (
        r.status_code == 200
        and r.json()["notes"] is None
        and r.json()["due_date"] is None
    )
    assert r.json()["items"] == [] and r.json()["total"] == "0.00"
    assert count(api, "invoice.updated") == 2


@pytest.mark.parametrize(
    "items",
    [
        [dict(description="A", quantity=0.1, unit_price="1")],
        [dict(description="A", quantity=True, unit_price="1")],
        [dict(description="A", quantity="0", unit_price="1")],
        [dict(description="A", quantity="-1", unit_price="1")],
        [dict(description="A", quantity="NaN", unit_price="1")],
        [dict(description="A", quantity="Infinity", unit_price="1")],
        [dict(description="A", quantity="1.0001", unit_price="1")],
        [dict(description="A", quantity="1000000000000", unit_price="1")],
        [dict(description="A", quantity="1", unit_price=1.2)],
        [dict(description="A", quantity="1", unit_price=True)],
        [dict(description="A", quantity="1", unit_price="NaN")],
        [dict(description="A", quantity="1", unit_price="1.001")],
        [dict(description="A", quantity="2", unit_price="9999999999999.99")],
        [dict(description="A", quantity="1", unit_price="6000000000000")] * 2,
        [dict(description=" ", quantity="1", unit_price="1")],
        [dict(description="A", quantity="1", unit_price="1", line_total="0")],
    ],
)
def test_invalid_amounts_rejected_without_side_effects(api, items):
    r = create(api, items=items)
    assert r.status_code == 422, r.text
    assert api["db"].scalar(select(func.count()).select_from(Invoice)) == 0
    assert count(api, "invoice.created") == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"currency": None},
        {"currency": "GBP"},
        {"client_id": None},
        {"invoice_number": "hack"},
        {"total": "100"},
        {"status": "issued"},
        {"billing_snapshot": {}},
        {"paid_at": "2026-11-29T00:00:00Z"},
    ],
)
def test_server_fields_and_currency_validation(api, changes):
    assert create(api, **changes).status_code == 422


def test_scope_reassignment_foreign_mutation_and_client_only(api):
    own = create(api).json()
    foreign = create(api, "other", deal_id=str(api["foreign"].id)).json()
    client_only = create(api, "manager", deal_id=None).json()
    api["login"]()
    assert api["client"].get("/api/v1/invoices?page_size=1").json()["total"] == 1
    assert (
        api["client"].get("/api/v1/invoices?page_size=1&page=2").json()["items"] == []
    )
    for id in (foreign["id"], client_only["id"], str(uuid4())):
        url = "/api/v1/invoices/" + id
        assert api["client"].get(url).status_code == 404
        assert (
            api["client"]
            .patch(url, json={"notes": "hack"}, headers=api["login"]())
            .status_code
            == 404
        )
    assert create(api, deal_id=None).status_code == 403
    assert create(api, deal_id=str(api["foreign"].id)).status_code == 404
    h = api["login"]("admin")
    assert (
        api["client"]
        .patch(
            f"/api/v1/deals/{api['own'].id}",
            json={"owner_user_id": str(api["actors"]["other"].id)},
            headers=h,
        )
        .status_code
        == 200
    )
    api["login"]()
    assert api["client"].get("/api/v1/invoices/" + own["id"]).status_code == 404
    api["login"]("other")
    assert api["client"].get("/api/v1/invoices/" + own["id"]).status_code == 200


def test_context_validation_and_deal_client_guard(api):
    assert create(api, client_id=str(api["data"]["other"].id)).status_code == 409
    assert create(api, "admin", deal_id=None, client_id=str(uuid4())).status_code == 404
    assert create(api, deal_id=str(uuid4())).status_code == 404
    row = create(api).json()
    h = api["login"]("admin")
    r = api["client"].patch(
        f"/api/v1/deals/{api['own'].id}",
        json={"client_id": str(api["data"]["other"].id)},
        headers=h,
    )
    assert (
        r.status_code == 409 and r.json()["error"]["code"] == "INVOICE_CLIENT_MISMATCH"
    )
    url = "/api/v1/invoices/" + row["id"]
    assert (
        api["client"]
        .patch(url, json={"client_id": str(api["data"]["other"].id)}, headers=h)
        .status_code
        == 409
    )
    r = api["client"].patch(
        url,
        json={"client_id": str(api["data"]["other"].id), "deal_id": None},
        headers=h,
    )
    assert r.status_code == 200 and r.json()["deal_id"] is None


@pytest.mark.parametrize("status", ["issued", "paid", "cancelled"])
def test_only_draft_editable(api, status):
    row = create(api).json()
    url = "/api/v1/invoices/" + row["id"]
    api["db"].execute(
        update(Invoice)
        .where(Invoice.id == row["id"])
        .values(status=status, invoice_number="test-" + row["id"])
    )
    r = api["client"].patch(
        url, json={"items": [], "currency": "USD"}, headers=api["login"]()
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "INVOICE_IMMUTABLE"
    saved = api["client"].get(url).json()
    assert saved["total"] == row["total"] and saved["currency"] == row["currency"]


def test_security_and_page_limits(api):
    for path in (
        "/invoices",
        "/invoices/" + str(uuid4()),
        f"/clients/{uuid4()}/invoices",
        f"/deals/{uuid4()}/invoices",
    ):
        assert api["client"].get("/api/v1" + path).status_code == 401
    api["login"]()
    assert api["client"].post("/api/v1/invoices", json={}).status_code == 403
    assert (
        api["client"].patch("/api/v1/invoices/" + str(uuid4()), json={}).status_code
        == 403
    )
    assert (
        api["client"]
        .post("/api/v1/invoices/from-deal/" + str(uuid4()), json={})
        .status_code
        == 403
    )
    for query in ("page=0", "page_size=101", "client_id=bad"):
        assert api["client"].get("/api/v1/invoices?" + query).status_code == 422
    assert (
        api["client"].get("/api/v1/clients/" + str(uuid4()) + "/invoices").status_code
        == 404
    )
    assert (
        api["client"]
        .get("/api/v1/deals/" + str(api["foreign"].id) + "/invoices")
        .status_code
        == 404
    )


@pytest.mark.parametrize("mutation", ["create", "update"])
def test_audit_failure_rolls_back_invoice_items_and_total(api, monkeypatch, mutation):
    from app.modules.invoices import repository

    row = create(api).json()
    h = api["login"]()
    api["db"].commit()

    def fail(*args, **kwargs):
        raise RuntimeError("injected audit failure")

    monkeypatch.setattr(repository, "audit", fail)
    if mutation == "create":
        r = api["client"].post(
            "/api/v1/invoices",
            json={"client_id": row["client_id"], "deal_id": row["deal_id"]},
            headers=h,
        )
    else:
        r = api["client"].patch(
            "/api/v1/invoices/" + row["id"], json={"items": []}, headers=h
        )
    assert r.status_code == 500
    api["db"].rollback()
    assert api["db"].scalar(select(func.count()).select_from(Invoice)) == 1
    assert api["client"].get("/api/v1/invoices/" + row["id"]).json() == row


@pytest.mark.parametrize("context", ["client", "deal"])
def test_archived_context_allows_reads_but_not_draft_writes(api, context):
    row = create(api).json()
    h = api["login"]("admin")
    path = (
        ("/clients/" + str(api["data"]["client"].id))
        if context == "client"
        else ("/deals/" + str(api["own"].id))
    )
    assert (
        api["client"].post("/api/v1" + path + "/archive", headers=h).status_code == 200
    )
    assert api["client"].get("/api/v1/invoices/" + row["id"]).status_code == 200
    assert create(api).status_code == 409
    assert (
        api["client"]
        .patch(
            "/api/v1/invoices/" + row["id"],
            json={"notes": "new"},
            headers=api["login"](),
        )
        .status_code
        == 409
    )


def test_patch_overflow_preserves_previous_items_and_total(api):
    row = create(api).json()
    url = "/api/v1/invoices/" + row["id"]
    r = api["client"].patch(
        url,
        json={
            "items": [
                dict(
                    description="Overflow", quantity="2", unit_price="9999999999999.99"
                )
            ]
        },
        headers=api["login"](),
    )
    assert r.status_code == 422
    assert api["client"].get(url).json() == row
    assert count(api, "invoice.updated") == 0
