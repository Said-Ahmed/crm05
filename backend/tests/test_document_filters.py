from datetime import datetime, timezone
from uuid import uuid4
import pytest
from sqlalchemy import update
from app.modules.documents.models import Document
from test_document_api import api


def test_combined_filters_literal_search_and_inclusive_utc_dates(api):
    row = api["upload"](
        title="Договор 100%_\\ Точный", client_id=str(api["data"]["client"].id)
    ).json()
    api["upload"](title="Договор 100 других", document_type="commercial_offer")
    api["db"].execute(
        update(Document)
        .where(Document.id == row["id"])
        .values(
            created_at=datetime(2026, 11, 29, 23, 59, 59, 999999, tzinfo=timezone.utc)
        )
    )
    params = dict(
        q="%_\\",
        document_type="contract",
        client_id=str(api["data"]["client"].id),
        deal_id=str(api["own"].id),
        created_from="2026-11-29",
        created_to="2026-11-29",
        page_size=1,
    )
    r = api["client"].get("/api/v1/documents", params=params)
    assert r.status_code == 200, r.text
    assert r.json()["total"] == 1 and r.json()["items"][0]["id"] == row["id"]
    assert (
        api["client"]
        .get("/api/v1/documents", params={**params, "page": 2})
        .json()["items"]
        == []
    )
    assert (
        api["client"].get("/api/v1/documents", params={"q": "ТОЧНЫЙ"}).json()["total"]
        == 1
    )
    assert (
        api["client"].get("/api/v1/documents", params={"q": "missing"}).json()["total"]
        == 0
    )
    assert (
        api["client"]
        .get("/api/v1/documents", params={"document_type": "commercial_offer"})
        .json()["total"]
        == 1
    )
    assert (
        api["client"]
        .get("/api/v1/documents", params={"document_type": "invoice"})
        .json()["total"]
        == 0
    )


def test_filters_do_not_widen_scope_and_find_deal_only_context(api):
    own = api["upload"]().json()
    api["upload"]("other", deal_id=str(api["foreign"].id), title="Secret")
    api["upload"](
        "manager", deal_id="", client_id=str(api["data"]["client"].id), title="Secret"
    )
    api["login"]()
    assert (
        api["client"].get("/api/v1/documents", params={"q": "Secret"}).json()["total"]
        == 0
    )
    r = (
        api["client"]
        .get("/api/v1/documents", params={"client_id": str(api["data"]["client"].id)})
        .json()
    )
    assert r["total"] == 1 and r["items"][0]["id"] == own["id"]
    assert (
        api["client"]
        .get("/api/v1/documents", params={"deal_id": str(api["foreign"].id)})
        .status_code
        == 404
    )
    assert (
        api["client"]
        .get("/api/v1/documents", params={"client_id": str(uuid4())})
        .status_code
        == 404
    )


@pytest.mark.parametrize(
    "params",
    [
        {"created_from": "2026-12-01", "created_to": "2026-11-01"},
        {"created_from": "bad"},
        {"document_type": "other"},
        {"client_id": "bad"},
        {"q": "x" * 321},
    ],
)
def test_filter_validation(api, params):
    api["login"]()
    assert api["client"].get("/api/v1/documents", params=params).status_code == 422


def test_empty_search_and_max_date_are_valid(api):
    api["upload"]()
    assert (
        api["client"]
        .get("/api/v1/documents", params={"q": "  ", "created_to": "9999-12-31"})
        .json()["total"]
        == 1
    )


@pytest.mark.parametrize(
    "fields",
    [
        {"document_type": "invoice"},
        {"invoice_id": str(uuid4())},
        {"uploaded_by": str(uuid4())},
        {"storage_key": "injected"},
        {"document_type": "Invoice"},
    ],
)
def test_manual_invoice_and_server_fields_cannot_bypass_upload_schema(api, fields):
    from sqlalchemy import select, func

    response = api["upload"](**fields)
    assert response.status_code == 422, response.text
    assert api["db"].scalar(select(func.count()).select_from(Document)) == 0
    assert not list(api["root"].iterdir())
