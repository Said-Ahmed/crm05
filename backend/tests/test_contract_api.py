from uuid import uuid4
import pytest
from sqlalchemy import select, func
from app.modules.audit.models import AuditLog
from app.modules.contracts.models import Contract
from app.modules.documents.models import Document
from test_document_api import api


def audit_count(api, action):
    return api["db"].scalar(
        select(func.count()).select_from(AuditLog).where(AuditLog.action == action)
    )


def create(api, role="sales", doc=None, **changes):
    if doc is None:
        response = api["upload"](role)
        assert response.status_code == 201, response.text
        doc = response.json()
    payload = dict(
        document_id=doc["id"],
        client_id=str(api["data"]["client"].id),
        deal_id=doc["deal_id"],
        contract_number=" Д-001 ",
        contract_date="2026-11-01",
        valid_until="2027-11-01",
    )
    payload.update(changes)
    return api["client"].post(
        "/api/v1/contracts", json=payload, headers=api["login"](role)
    )


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
def test_create_read_patch_and_related_lists(api, role):
    r = create(api, role)
    assert r.status_code == 201, r.text
    row = r.json()
    url = "/api/v1/contracts/" + row["id"]
    assert row["contract_number"] == "Д-001" and row["created_by"] == str(
        api["actors"][role].id
    )
    assert row["client_id"] == str(api["data"]["client"].id) and row["deal_id"] == str(
        api["own"].id
    )
    assert "storage_key" not in row
    assert api["client"].get(url).json() == row
    for path in (
        "/contracts",
        f"/clients/{api['data']['client'].id}/contracts",
        f"/deals/{api['own'].id}/contracts",
    ):
        result = api["client"].get("/api/v1" + path).json()
        assert result["total"] == 1 and result["items"][0]["id"] == row["id"]
    h = api["login"](role)
    r = api["client"].patch(
        url, json={"contract_number": " Д-002 ", "valid_until": None}, headers=h
    )
    assert (
        r.status_code == 200
        and r.json()["contract_number"] == "Д-002"
        and r.json()["valid_until"] is None
    )
    assert r.json()["contract_date"] == "2026-11-01"
    saved = r.json()
    assert api["client"].patch(url, json={}, headers=h).json() == saved
    assert (
        api["client"].patch(url, json={"contract_number": "Д-002"}, headers=h).json()
        == saved
    )
    assert (
        audit_count(api, "contract.created")
        == audit_count(api, "contract.updated")
        == 1
    )
    log = api["db"].scalar(
        select(AuditLog).where(AuditLog.action == "contract.updated")
    )
    assert (
        log.old_values["contract_number"] == "Д-001"
        and log.new_values["valid_until"] is None
    )
    assert (
        api["client"]
        .get("/api/v1/documents/" + row["document_id"] + "/download")
        .status_code
        == 200
    )


def test_client_only_and_optional_metadata(api):
    doc = api["upload"](
        "manager", deal_id="", client_id=str(api["data"]["client"].id)
    ).json()
    r = create(
        api, "manager", doc, contract_number=None, contract_date=None, valid_until=None
    )
    assert r.status_code == 201, r.text
    assert r.json()["deal_id"] is None and r.json()["contract_number"] is None
    api["login"]()
    assert api["client"].get("/api/v1/contracts/" + r.json()["id"]).status_code == 404
    assert api["client"].get("/api/v1/contracts").json()["total"] == 0
    assert create(api, "sales", doc).status_code == 404


def test_uniqueness_and_document_type(api):
    doc = api["upload"]().json()
    assert create(api, doc=doc).status_code == 201
    assert create(api, doc=doc).json()["error"]["code"] == "CONTRACT_EXISTS"
    offer = api["upload"](document_type="commercial_offer").json()
    assert create(api, doc=offer).json()["error"]["code"] == "DOCUMENT_TYPE_MISMATCH"
    assert audit_count(api, "contract.created") == 1


@pytest.mark.parametrize(
    "changes,status,code",
    [
        ({"document_id": str(uuid4())}, 404, "NOT_FOUND"),
        ({"client_id": str(uuid4())}, 409, "DOCUMENT_CLIENT_MISMATCH"),
        ({"deal_id": None}, 409, "DOCUMENT_CONTEXT_MISMATCH"),
        ({"deal_id": str(uuid4())}, 409, "DOCUMENT_CONTEXT_MISMATCH"),
        ({"contract_number": " "}, 422, "VALIDATION_ERROR"),
        ({"contract_number": "x" * 101}, 422, "VALIDATION_ERROR"),
        ({"contract_date": "bad"}, 422, "VALIDATION_ERROR"),
        ({"valid_until": "2026-10-01"}, 422, "VALIDATION_ERROR"),
        ({"client_id": None}, 422, "VALIDATION_ERROR"),
        ({"created_by": str(uuid4())}, 422, "VALIDATION_ERROR"),
        ({"title": "unapproved"}, 422, "VALIDATION_ERROR"),
    ],
)
def test_creation_validation_no_contract_side_effects(api, changes, status, code):
    r = create(api, **changes)
    assert r.status_code == status and r.json()["error"]["code"] == code, r.text
    assert api["db"].scalar(select(func.count()).select_from(Contract)) == 0
    assert audit_count(api, "contract.created") == 0


def test_explicit_document_client_and_deal_must_match(api):
    doc = api["upload"](
        "admin", deal_id="", client_id=str(api["data"]["other"].id)
    ).json()
    assert (
        create(api, "admin", doc).json()["error"]["code"] == "DOCUMENT_CLIENT_MISMATCH"
    )
    doc = api["upload"]("admin", client_id=str(api["data"]["client"].id)).json()
    assert (
        create(api, "admin", doc, client_id=str(api["data"]["other"].id)).status_code
        == 409
    )
    assert create(api, "admin", doc, deal_id=str(api["foreign"].id)).status_code == 409


@pytest.mark.parametrize(
    "change",
    [
        {"document_id": str(uuid4())},
        {"client_id": str(uuid4())},
        {"deal_id": None},
        {"created_at": "2026-11-01T00:00:00Z"},
        {"archived_at": None},
        {"contract_date": "2028-01-01"},
        {"valid_until": "2026-10-01"},
        {"contract_number": " "},
    ],
)
def test_patch_combined_validation_preserves_saved_state(api, change):
    row = create(api).json()
    url = "/api/v1/contracts/" + row["id"]
    r = api["client"].patch(url, json=change, headers=api["login"]())
    assert r.status_code == 422, r.text
    assert api["client"].get(url).json() == row
    assert audit_count(api, "contract.updated") == 0


def test_scope_before_total_and_reassignment(api):
    own = create(api).json()
    foreign_doc = api["upload"]("other", deal_id=str(api["foreign"].id)).json()
    foreign = create(api, "other", foreign_doc).json()
    api["login"]()
    assert api["client"].get("/api/v1/contracts?page_size=1").json()["total"] == 1
    assert (
        api["client"].get("/api/v1/contracts?page_size=1&page=2").json()["items"] == []
    )
    for id in (foreign["id"], str(uuid4())):
        url = "/api/v1/contracts/" + id
        assert api["client"].get(url).status_code == 404
        assert (
            api["client"]
            .patch(url, json={"contract_number": "hacked"}, headers=api["login"]())
            .status_code
            == 404
        )
    assert (
        api["client"].get(f"/api/v1/deals/{api['foreign'].id}/contracts").status_code
        == 404
    )
    api["login"]("manager")
    assert api["client"].get("/api/v1/contracts?page_size=1").json()["total"] == 2
    h = api["login"]("admin")
    r = api["client"].patch(
        f"/api/v1/deals/{api['own'].id}",
        json={"owner_user_id": str(api["actors"]["other"].id)},
        headers=h,
    )
    assert r.status_code == 200, r.text
    api["login"]()
    assert api["client"].get("/api/v1/contracts/" + own["id"]).status_code == 404
    api["login"]("other")
    assert api["client"].get("/api/v1/contracts/" + own["id"]).status_code == 200


@pytest.mark.parametrize("archive", ["document", "deal", "client"])
def test_archived_context_readable_not_editable(api, archive):
    row = create(api).json()
    h = api["login"]("admin")
    url = "/api/v1/contracts/" + row["id"]
    if archive == "document":
        path = "/documents/" + row["document_id"]
    elif archive == "deal":
        path = "/deals/" + str(api["own"].id)
    else:
        path = "/clients/" + str(api["data"]["client"].id)
    assert (
        api["client"].post("/api/v1" + path + "/archive", headers=h).status_code == 200
    )
    assert api["client"].get(url).status_code == 200
    assert (
        api["client"].patch(url, json={"contract_number": "new"}, headers=h).status_code
        == 409
    )
    if archive == "document":
        archived_doc = (
            api["client"].get("/api/v1/documents/" + row["document_id"]).json()
        )
        assert (
            create(api, "admin", archived_doc).json()["error"]["code"]
            == "DOCUMENT_ARCHIVED"
        )


def test_auth_csrf_missing_parent_and_pagination(api):
    for path in (
        "/contracts",
        "/contracts/" + str(uuid4()),
        f"/clients/{uuid4()}/contracts",
        f"/deals/{uuid4()}/contracts",
    ):
        assert api["client"].get("/api/v1" + path).status_code == 401
    api["login"]()
    assert api["client"].post("/api/v1/contracts", json={}).status_code == 403
    assert (
        api["client"].patch("/api/v1/contracts/" + str(uuid4()), json={}).status_code
        == 403
    )
    assert api["client"].get(f"/api/v1/clients/{uuid4()}/contracts").status_code == 404
    for query in ("page=0", "page_size=101", "client_id=bad"):
        assert api["client"].get("/api/v1/contracts?" + query).status_code == 422


@pytest.mark.parametrize("mutation", ["create", "update"])
def test_failed_audit_rolls_back_contract(api, monkeypatch, mutation):
    from app.modules.contracts import repository

    doc = api["upload"]().json()
    row = create(api, doc=doc).json() if mutation == "update" else None
    h = api["login"]()
    api["db"].commit()

    def fail(*args, **kwargs):
        raise RuntimeError("audit failure")

    monkeypatch.setattr(repository, "audit", fail)
    if mutation == "create":
        response = api["client"].post(
            "/api/v1/contracts",
            json={
                "document_id": doc["id"],
                "client_id": str(api["data"]["client"].id),
                "deal_id": doc["deal_id"],
            },
            headers=h,
        )
    else:
        response = api["client"].patch(
            "/api/v1/contracts/" + row["id"],
            json={"contract_number": "lost"},
            headers=h,
        )
    assert response.status_code == 500
    api["db"].rollback()
    if row:
        assert (
            api["client"]
            .get("/api/v1/contracts/" + row["id"])
            .json()["contract_number"]
            == row["contract_number"]
        )
    else:
        assert api["db"].scalar(select(func.count()).select_from(Contract)) == 0
    assert (
        api["client"].get("/api/v1/documents/" + doc["id"] + "/download").status_code
        == 200
    )


def test_patch_clears_nullable_dates_and_validates_resulting_period(api):
    row = create(api).json()
    url = "/api/v1/contracts/" + row["id"]
    h = api["login"]()
    response = api["client"].patch(
        url, json={"contract_date": None, "contract_number": None}, headers=h
    )
    assert (
        response.status_code == 200
        and response.json()["contract_date"] is None
        and response.json()["contract_number"] is None
    )
    assert (
        api["client"]
        .patch(url, json={"contract_date": "2028-01-01"}, headers=h)
        .status_code
        == 422
    )
    assert (
        api["client"]
        .patch(
            url,
            json={"contract_date": "2028-01-01", "valid_until": "2029-01-01"},
            headers=h,
        )
        .status_code
        == 200
    )


def test_invoice_file_cannot_be_used_as_contract(api):
    doc = api["upload"]().json()
    record = api["db"].get(Document, doc["id"])
    record.document_type = "invoice"
    api["db"].flush()
    assert create(api, doc=doc).json()["error"]["code"] == "DOCUMENT_TYPE_MISMATCH"


def test_contract_list_filters_and_configured_page_size(api, monkeypatch):
    from app.core.config import get_settings

    row = create(api).json()
    r = (
        api["client"]
        .get(
            "/api/v1/contracts",
            params={
                "client_id": str(api["data"]["client"].id),
                "deal_id": str(api["own"].id),
            },
        )
        .json()
    )
    assert r["total"] == 1 and r["items"][0]["id"] == row["id"]
    assert (
        api["client"]
        .get("/api/v1/contracts", params={"client_id": str(api["data"]["other"].id)})
        .json()["total"]
        == 0
    )
    monkeypatch.setattr(get_settings(), "max_page_size", 2)
    assert api["client"].get("/api/v1/contracts?page_size=3").status_code == 422
    assert api["client"].get("/api/v1/contracts?page_size=2").status_code == 200


def test_document_filter_respects_document_and_contract_scope(api):
    own = create(api).json()
    foreign_doc = api["upload"]("other", deal_id=str(api["foreign"].id)).json()
    foreign = create(api, "other", foreign_doc).json()
    api["login"]()
    result = api["client"].get(
        "/api/v1/contracts", params={"document_id": own["document_id"]}
    )
    assert (
        result.status_code == 200
        and result.json()["total"] == 1
        and result.json()["items"][0]["id"] == own["id"]
    )
    for document_id in (foreign["document_id"], str(uuid4())):
        assert (
            api["client"]
            .get("/api/v1/contracts", params={"document_id": document_id})
            .status_code
            == 404
        )
    api["login"]("admin")
    assert (
        api["client"]
        .get("/api/v1/contracts", params={"document_id": foreign["document_id"]})
        .json()["items"][0]["id"]
        == foreign["id"]
    )
    assert (
        api["client"]
        .get("/api/v1/contracts", params={"document_id": "invalid"})
        .status_code
        == 422
    )
