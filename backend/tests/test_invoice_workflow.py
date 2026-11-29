from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from uuid import uuid4
import pytest
from sqlalchemy import select, func, update
from pypdf import PdfReader
from app.modules.settings.models import CompanySettings
from app.modules.invoices.models import Invoice, InvoiceSequence
from app.modules.documents.models import Document
from app.modules.audit.models import AuditLog
from app.modules.invoices import workflow
from test_document_api import api
from test_invoice_api import create


def configure(api, **changes):
    payload = dict(
        company_name="ООО Поставщик",
        legal_name="Общество Поставщик",
        tax_id="7700000000",
        timezone="Europe/Moscow",
        invoice_prefix="INV",
        bank_details=dict(
            bank_name="Тестовый банк",
            bic="044525225",
            settlement_account="40702810000000000001",
            correspondent_account="30101810000000000001",
        ),
    )
    payload.update(changes)
    response = api["client"].patch(
        "/api/v1/settings/company", json=payload, headers=api["login"]("admin")
    )
    assert response.status_code == 200, response.text
    return response.json()


def issue(api, row, role="manager"):
    return api["client"].post(
        "/api/v1/invoices/" + row["id"] + "/issue", headers=api["login"](role)
    )


def count(api, model):
    return api["db"].scalar(select(func.count()).select_from(model))


def test_issue_snapshots_pdf_immutability_idempotency_and_payment(api):
    configure(api)
    row = create(api, due_date="2026-11-01").json()
    r = issue(api, row)
    assert r.status_code == 200, r.text
    issued = r.json()
    assert issued["status"] == "issued" and issued["invoice_number"].startswith("INV-")
    assert (
        issued["billing_snapshot"]["display_name"] == api["data"]["client"].display_name
    )
    assert (
        issued["company_snapshot"]["company_name"] == "ООО Поставщик"
        and issued["overdue"]
    )
    url = "/api/v1/invoices/" + row["id"]
    pdf = api["client"].get(url + "/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
    assert pdf.headers["cache-control"] == "private, no-store"
    content = "\n".join(p.extract_text() for p in PdfReader(BytesIO(pdf.content)).pages)
    assert content.index("Тестовый банк") < content.index("Покупатель")
    assert (
        "Поставщик" in content
        and issued["invoice_number"] in content
        and "0.02" in content
        and "Тестовый банк" in content
    )
    before = count(api, AuditLog)
    assert issue(api, row).json()["invoice_number"] == issued["invoice_number"]
    assert count(api, AuditLog) == before and count(api, Document) == 1
    api["data"]["client"].display_name = "Изменённый покупатель"
    api["db"].flush()
    configure(api, company_name="Новая компания", bank_details=None)
    assert api["client"].get(url + "/pdf").content == pdf.content
    saved = api["client"].get(url).json()
    assert saved["company_snapshot"]["company_name"] == "ООО Поставщик"
    assert saved["billing_snapshot"] == issued["billing_snapshot"]
    h = api["login"]("manager")
    paid = api["client"].post(url + "/mark-paid", headers=h)
    assert (
        paid.status_code == 200
        and paid.json()["paid_at"]
        and not paid.json()["overdue"]
    )
    assert (
        api["client"].post(url + "/mark-paid", headers=h).json()["paid_at"]
        == paid.json()["paid_at"]
    )
    assert (
        api["client"]
        .post(url + "/cancel", json={"reason": "Нельзя"}, headers=h)
        .status_code
        == 409
    )
    assert api["client"].get(url + "/pdf").content == pdf.content


def test_cancellation_reason_and_retries_preserve_pdf(api):
    configure(api)
    row = create(api).json()
    issued = issue(api, row).json()
    url = "/api/v1/invoices/" + row["id"]
    h = api["login"]("manager")
    pdf = api["client"].get(url + "/pdf").content
    for payload in ({}, {"reason": "  "}, {"reason": "x", "status": "paid"}):
        assert (
            api["client"].post(url + "/cancel", json=payload, headers=h).status_code
            == 422
        )
    r = api["client"].post(
        url + "/cancel", json={"reason": " Ошибка реквизитов "}, headers=h
    )
    assert (
        r.status_code == 200
        and r.json()["cancel_reason"] == "Ошибка реквизитов"
        and r.json()["cancelled_at"]
    )
    count_before = count(api, AuditLog)
    assert (
        api["client"]
        .post(url + "/cancel", json={"reason": "Ошибка реквизитов"}, headers=h)
        .json()
        == r.json()
    )
    assert count(api, AuditLog) == count_before
    assert (
        api["client"]
        .post(url + "/cancel", json={"reason": "Другая"}, headers=h)
        .status_code
        == 409
    )
    assert api["client"].post(url + "/mark-paid", headers=h).status_code == 409
    assert (
        api["client"].patch(url, json={"notes": "Edit"}, headers=h).status_code == 409
    )
    assert api["client"].get(url + "/pdf").content == pdf


def test_unconfigured_or_empty_draft_never_allocates_number(api):
    row = create(api).json()
    r = issue(api, row)
    assert (
        r.status_code == 409 and r.json()["error"]["code"] == "COMPANY_NOT_CONFIGURED"
    )
    configure(api)
    empty = create(api, items=[]).json()
    assert issue(api, empty).status_code == 422
    assert count(api, InvoiceSequence) == count(api, Document) == 0
    assert (
        api["client"].get("/api/v1/invoices/" + row["id"] + "/pdf").status_code == 409
    )


def test_business_day_boundaries_and_overdue_filter(api, monkeypatch):
    configure(api, timezone="Pacific/Kiritimati")
    monkeypatch.setattr(
        workflow, "now", lambda: datetime(2026, 12, 31, 12, tzinfo=timezone.utc)
    )
    row = create(api, due_date="2027-01-01").json()
    issued = issue(api, row).json()
    assert (
        issued["issue_date"] == "2027-01-01"
        and issued["invoice_number"] == "INV-2027-000001"
        and issued["overdue"]
    )
    response = (
        api["client"]
        .get("/api/v1/invoices?status=overdue&currency=RUB&page_size=1")
        .json()
    )
    assert response["total"] == 1 and response["items"][0]["id"] == row["id"]
    assert api["client"].get("/api/v1/invoices?status=paid").json()["total"] == 0
    assert (
        api["client"]
        .get("/api/v1/invoices?date_from=2027-01-02&date_to=2026-01-01")
        .status_code
        == 422
    )


@pytest.mark.parametrize("role", ["sales", "other"])
def test_financial_actions_role_and_foreign_pdf_scope(api, role):
    configure(api)
    row = create(api).json()
    issue(api, row)
    url = "/api/v1/invoices/" + row["id"]
    h = api["login"](role)
    for suffix, payload in [
        ("/issue", None),
        ("/mark-paid", None),
        ("/cancel", {"reason": "No"}),
    ]:
        assert (
            api["client"].post(url + suffix, json=payload, headers=h).status_code == 403
        )
    assert api["client"].get(url + "/pdf").status_code == (
        200 if role == "sales" else 404
    )
    assert (
        api["client"]
        .patch("/api/v1/settings/company", json={"company_name": "Hack"}, headers=h)
        .status_code
        == 403
    )
    assert api["client"].get("/api/v1/settings/company").status_code == 403


@pytest.mark.parametrize("failure", ["render", "storage", "audit", "commit"])
def test_issue_failure_rolls_back_sequence_snapshots_document_and_file(
    api, monkeypatch, failure
):
    configure(api)
    row = create(api).json()
    h = api["login"]("manager")
    api["db"].commit()

    def fail(*a, **k):
        raise RuntimeError("injected issue failure")

    if failure == "render":
        monkeypatch.setattr(workflow, "render_invoice", fail)
    elif failure == "storage":
        from app.modules.documents.storage import LocalStorage

        monkeypatch.setattr(LocalStorage, "put", fail)
    elif failure == "audit":
        monkeypatch.setattr(workflow.repo, "audit", fail)
    else:
        monkeypatch.setattr(api["db"], "commit", fail)
    assert (
        api["client"]
        .post("/api/v1/invoices/" + row["id"] + "/issue", headers=h)
        .status_code
        == 500
    )
    api["db"].rollback()
    assert count(api, InvoiceSequence) == 0 and count(api, Document) == 0
    assert not list(api["root"].iterdir())
    saved = api["client"].get("/api/v1/invoices/" + row["id"]).json()
    assert (
        saved["status"] == "draft"
        and saved["invoice_number"] is None
        and saved["billing_snapshot"] is None
        and saved["company_snapshot"] is None
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"timezone": "Not/AZone"},
        {"invoice_prefix": "../bad"},
        {"company_name": "  "},
        {"default_currency": None},
        {"bank_details": {"bic": "123"}},
        {"bank_details": {"unknown": "x"}},
    ],
)
def test_company_configuration_validation(api, changes):
    assert (
        api["client"]
        .patch("/api/v1/settings/company", json=changes, headers=api["login"]("admin"))
        .status_code
        == 422
    )


def test_preview_schema_csrf_and_exact_rounding(api):
    h = api["login"]()
    items = [dict(description="A", quantity="0.5", unit_price="0.01")] * 2
    r = api["client"].post("/api/v1/invoices/preview", json={"items": items}, headers=h)
    assert r.status_code == 200 and r.json()["total"] == "0.02"
    assert (
        api["client"]
        .post("/api/v1/invoices/preview", json={"items": items})
        .status_code
        == 403
    )
    assert (
        api["client"]
        .post(
            "/api/v1/invoices/preview", json={"items": items, "total": "1"}, headers=h
        )
        .status_code
        == 422
    )
    assert count(api, Invoice) == 0


def test_transition_history_idempotency_and_scope(api):
    configure(api)
    row = create(api).json()
    issue(api, row)
    url = "/api/v1/invoices/" + row["id"]
    h = api["login"]("manager")
    api["client"].post(url + "/mark-paid", headers=h)
    api["client"].post(url + "/mark-paid", headers=h)
    history = api["client"].get(url + "/history?page_size=2").json()
    assert history["total"] == 3 and [r["action"] for r in history["items"]] == [
        "invoice.created",
        "invoice.issued",
    ]
    assert (
        api["client"]
        .get(url + "/history?page=2&page_size=2")
        .json()["items"][0]["action"]
        == "invoice.paid"
    )
    api["login"]("other")
    assert api["client"].get(url + "/history").status_code == 404
    assert api["client"].get(url + "/pdf").status_code == 404


@pytest.mark.parametrize("action", ["mark-paid", "cancel"])
def test_transition_audit_failure_rolls_back_status(api, monkeypatch, action):
    configure(api)
    row = create(api).json()
    issued = issue(api, row).json()
    h = api["login"]("manager")
    api["db"].commit()

    def fail(*a, **k):
        raise RuntimeError("injected transition audit failure")

    monkeypatch.setattr(workflow.repo, "audit", fail)
    r = api["client"].post(
        "/api/v1/invoices/" + row["id"] + "/" + action,
        json={"reason": "Ошибка"} if action == "cancel" else None,
        headers=h,
    )
    assert r.status_code == 500
    api["db"].rollback()
    saved = api["client"].get("/api/v1/invoices/" + row["id"]).json()
    assert (
        saved["status"] == "issued"
        and saved["paid_at"] is None
        and saved["cancel_reason"] is None
        and saved["cancelled_at"] is None
    )


def test_ambiguous_commit_keeps_committed_pdf_for_safe_retry(api, monkeypatch):
    from sqlalchemy.exc import DBAPIError

    configure(api)
    row = create(api).json()
    h = api["login"]("manager")
    api["db"].commit()
    original = api["db"].commit

    def ambiguous():
        original()
        raise DBAPIError(
            None,
            None,
            RuntimeError("connection lost after commit"),
            connection_invalidated=True,
        )

    monkeypatch.setattr(api["db"], "commit", ambiguous)
    assert (
        api["client"]
        .post("/api/v1/invoices/" + row["id"] + "/issue", headers=h)
        .status_code
        == 500
    )
    monkeypatch.setattr(api["db"], "commit", original)
    api["db"].rollback()
    assert len(list(api["root"].iterdir())) == 1
    assert (
        api["client"].get("/api/v1/invoices/" + row["id"] + "/pdf").status_code == 200
    )
    assert (
        issue(api, row).status_code == 200
        and count(api, InvoiceSequence) == 1
        and count(api, Document) == 1
    )


@pytest.mark.parametrize("field", ["company_name", "timezone", "invoice_prefix"])
def test_required_settings_cannot_be_cleared_after_configuration(api, field):
    configure(api)
    assert (
        api["client"]
        .patch(
            "/api/v1/settings/company",
            json={field: None},
            headers=api["login"]("admin"),
        )
        .status_code
        == 422
    )


def test_csrf_is_required_for_every_financial_transition(api):
    configure(api)
    row = create(api).json()
    api["login"]("manager")
    url = "/api/v1/invoices/" + row["id"]
    for suffix, body in [
        ("/issue", {}),
        ("/mark-paid", {}),
        ("/cancel", {"reason": "Reason"}),
    ]:
        assert api["client"].post(url + suffix, json=body).status_code == 403


def test_invoice_filters_dates_currency_and_hidden_foreign_totals(api):
    configure(api)
    own = create(api).json()
    foreign = create(
        api, "other", deal_id=str(api["foreign"].id), currency="EUR"
    ).json()
    issue(api, foreign)
    api["login"]()
    assert api["client"].get("/api/v1/invoices?currency=EUR").json()["total"] == 0
    r = api["client"].get("/api/v1/invoices?status=draft&page_size=1").json()
    assert r["total"] == 1 and r["items"][0]["id"] == own["id"]
    assert api["client"].get("/api/v1/invoices?status=issued").json()["total"] == 0
    for params in (
        {"status": "invalid"},
        {"currency": "GBP"},
        {"date_from": "invalid"},
    ):
        assert api["client"].get("/api/v1/invoices", params=params).status_code == 422
