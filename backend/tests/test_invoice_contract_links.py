from uuid import uuid4
import pytest
from sqlalchemy import select, func
from app.modules.contracts.models import Contract, ContractInvoiceLink
from app.modules.invoices.models import Invoice
from app.modules.audit.models import AuditLog
from test_document_api import api
from test_contract_api import create as create_contract
from test_invoice_api import create as create_invoice


def count(api, action):
    return api["db"].scalar(
        select(func.count()).select_from(AuditLog).where(AuditLog.action == action)
    )


def path(contract, invoice):
    return "/api/v1/contracts/" + contract["id"] + "/invoices/" + invoice["id"]


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
def test_many_to_many_and_unlink_preserves_entities_files_and_audit(api, role):
    contracts = [create_contract(api, role).json(), create_contract(api, role).json()]
    invoices = [create_invoice(api, role).json(), create_invoice(api, role).json()]
    h = api["login"](role)
    saved = []
    for contract in contracts:
        for invoice in invoices:
            response = api["client"].post(path(contract, invoice), headers=h)
            assert response.status_code == 200, response.text
            row = response.json()
            saved.append(row)
            assert api["client"].post(path(contract, invoice), headers=h).json() == row
    assert count(api, "contract_invoice_link.created") == 4
    assert api["db"].scalar(select(func.count()).select_from(ContractInvoiceLink)) == 4
    for contract in contracts:
        r = (
            api["client"]
            .get("/api/v1/contracts/" + contract["id"] + "/invoices?page_size=1")
            .json()
        )
        assert r["total"] == 2 and len(r["items"]) == 1
    for invoice in invoices:
        r = (
            api["client"]
            .get("/api/v1/invoices/" + invoice["id"] + "/contracts?page_size=1")
            .json()
        )
        assert r["total"] == 2 and len(r["items"]) == 1
    url = path(contracts[0], invoices[0])
    assert api["client"].delete(url, headers=h).status_code == 204
    assert api["client"].delete(url, headers=h).status_code == 204
    assert count(api, "contract_invoice_link.removed") == 1
    assert api["db"].scalar(select(func.count()).select_from(Contract)) == 2
    assert api["db"].scalar(select(func.count()).select_from(Invoice)) == 2
    assert (
        api["client"]
        .get("/api/v1/documents/" + contracts[0]["document_id"] + "/download")
        .status_code
        == 200
    )
    assert len(list(api["root"].iterdir())) == 2


def test_same_client_required_and_linked_invoice_client_cannot_change(api):
    contract = create_contract(api, "admin").json()
    other = create_invoice(
        api, "admin", deal_id=None, client_id=str(api["data"]["other"].id)
    ).json()
    h = api["login"]("admin")
    r = api["client"].post(path(contract, other), headers=h)
    assert (
        r.status_code == 409 and r.json()["error"]["code"] == "CONTRACT_CLIENT_MISMATCH"
    )
    invoice = create_invoice(api, "admin", deal_id=None).json()
    h = api["login"]("admin")
    assert api["client"].post(path(contract, invoice), headers=h).status_code == 200
    r = api["client"].patch(
        "/api/v1/invoices/" + invoice["id"],
        json={"client_id": str(api["data"]["other"].id)},
        headers=h,
    )
    assert (
        r.status_code == 409 and r.json()["error"]["code"] == "CONTRACT_CLIENT_MISMATCH"
    )
    assert (
        api["client"].get("/api/v1/invoices/" + invoice["id"]).json()["client_id"]
        == contract["client_id"]
    )


def test_both_record_scopes_apply_to_lists_before_count_and_mutations(api):
    own_contract = create_contract(api).json()
    foreign_doc = api["upload"]("other", deal_id=str(api["foreign"].id)).json()
    foreign_contract = create_contract(api, "other", foreign_doc).json()
    own_invoice = create_invoice(api).json()
    foreign_invoice = create_invoice(
        api, "other", deal_id=str(api["foreign"].id)
    ).json()
    h = api["login"]("manager")
    for contract in (own_contract, foreign_contract):
        for invoice in (own_invoice, foreign_invoice):
            assert (
                api["client"].post(path(contract, invoice), headers=h).status_code
                == 200
            )
    api["login"]()
    r = (
        api["client"]
        .get("/api/v1/contracts/" + own_contract["id"] + "/invoices?page_size=1")
        .json()
    )
    assert r["total"] == 1 and r["items"][0]["id"] == own_invoice["id"]
    r = (
        api["client"]
        .get("/api/v1/invoices/" + own_invoice["id"] + "/contracts?page_size=1")
        .json()
    )
    assert r["total"] == 1 and r["items"][0]["id"] == own_contract["id"]
    assert (
        api["client"]
        .get("/api/v1/contracts/" + own_contract["id"] + "/invoices?page=2&page_size=1")
        .json()["items"]
        == []
    )
    for contract, invoice in (
        (own_contract, foreign_invoice),
        (foreign_contract, own_invoice),
    ):
        url = path(contract, invoice)
        h = api["login"]()
        assert api["client"].post(url, headers=h).status_code == 404
        assert api["client"].delete(url, headers=h).status_code == 404
    assert (
        api["client"]
        .get("/api/v1/contracts/" + foreign_contract["id"] + "/invoices")
        .status_code
        == 404
    )
    assert (
        api["client"]
        .get("/api/v1/invoices/" + foreign_invoice["id"] + "/contracts")
        .status_code
        == 404
    )


def test_archived_contract_file_prevents_new_link_but_unlink_allowed(api):
    contract = create_contract(api).json()
    invoice = create_invoice(api).json()
    other = create_invoice(api).json()
    h = api["login"]()
    assert api["client"].post(path(contract, invoice), headers=h).status_code == 200
    assert (
        api["client"]
        .post("/api/v1/documents/" + contract["document_id"] + "/archive", headers=h)
        .status_code
        == 200
    )
    assert (
        api["client"].post(path(contract, other), headers=h).json()["error"]["code"]
        == "DOCUMENT_ARCHIVED"
    )
    assert (
        api["client"]
        .get("/api/v1/invoices/" + invoice["id"] + "/contracts")
        .json()["total"]
        == 1
    )
    assert api["client"].delete(path(contract, invoice), headers=h).status_code == 204


@pytest.mark.parametrize("mutation", ["add", "remove"])
def test_link_audit_failure_rolls_back_association(api, monkeypatch, mutation):
    from app.modules.contracts import link_repository

    contract = create_contract(api).json()
    invoice = create_invoice(api).json()
    h = api["login"]()
    url = path(contract, invoice)
    if mutation == "remove":
        assert api["client"].post(url, headers=h).status_code == 200
    api["db"].commit()

    def fail(*args, **kwargs):
        raise RuntimeError("injected audit failure")

    monkeypatch.setattr(link_repository, "audit", fail)
    response = (
        api["client"].post(url, headers=h)
        if mutation == "add"
        else api["client"].delete(url, headers=h)
    )
    assert response.status_code == 500
    api["db"].rollback()
    assert api["db"].scalar(select(func.count()).select_from(ContractInvoiceLink)) == (
        1 if mutation == "remove" else 0
    )
    assert api["db"].scalar(select(func.count()).select_from(Contract)) == 1
    assert api["db"].scalar(select(func.count()).select_from(Invoice)) == 1


def test_links_auth_csrf_and_missing_records(api):
    contract = create_contract(api).json()
    invoice = create_invoice(api).json()
    url = path(contract, invoice)
    api["client"].cookies.clear()
    assert (
        api["client"]
        .get("/api/v1/contracts/" + contract["id"] + "/invoices")
        .status_code
        == 401
    )
    assert (
        api["client"]
        .get("/api/v1/invoices/" + invoice["id"] + "/contracts")
        .status_code
        == 401
    )
    api["login"]()
    assert api["client"].post(url).status_code == 403
    assert api["client"].delete(url).status_code == 403
    h = api["login"]()
    assert (
        api["client"].post(path({"id": str(uuid4())}, invoice), headers=h).status_code
        == 404
    )
    assert (
        api["client"].post(path(contract, {"id": str(uuid4())}), headers=h).status_code
        == 404
    )
