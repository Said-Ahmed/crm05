from uuid import uuid4
import pytest
from sqlalchemy import update
from app.modules.settings.models import CompanySettings
from test_deal_api import api


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
def test_company_currency_read_option(api, role):
    api["login"](role)
    api["db"].execute(update(CompanySettings).values(default_currency="EUR"))
    r = api["client"].get("/api/v1/deals/options")
    assert r.status_code == 200 and r.json() == {"default_currency": "EUR"}


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
def test_owner_options_are_minimal_and_role_protected(api, role):
    api["login"](role)
    api["actors"]["other"].is_active = False
    api["db"].flush()
    r = api["client"].get("/api/v1/deals/options/owners?page_size=1")
    if role == "sales":
        assert r.status_code == 403
        return
    assert (
        r.status_code == 200 and r.json()["total"] == 3 and len(r.json()["items"]) == 1
    )
    assert set(r.json()["items"][0]) == {"id", "full_name"}
    r = api["client"].get("/api/v1/deals/options/owners?q=Manager")
    assert r.json()["total"] == 1 and r.json()["items"][0]["id"] == str(
        api["actors"]["manager"].id
    )
    assert api["client"].get("/api/v1/deals/options/owners?page=0").status_code == 422


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
def test_client_deals_apply_scope_before_count(api, role):
    own = api["create"]().json()
    api["create"]("other")
    api["create"](client_id=str(api["data"]["other"].id))
    api["login"](role)
    url = f"/api/v1/clients/{api['data']['client'].id}/deals"
    r = api["client"].get(url + "?page_size=1")
    assert r.status_code == 200 and r.json()["total"] == (1 if role == "sales" else 2)
    view = r.json()["items"][0]
    assert view["client_name"] == "Company" and view["owner_name"]
    assert view["stage_name"] == "Новая сделка"
    assert "password_hash" not in view and "email" not in view
    history = (
        api["client"].get(f"/api/v1/deals/{own['id']}/stage-history").json()["items"][0]
    )
    assert (
        history["changed_by_name"] == "Sales"
        and history["new_stage_name"] == "Новая сделка"
    )
    if role == "sales":
        assert r.json()["items"][0]["id"] == own["id"]
    assert api["client"].get(url + "?page=99").json()["items"] == []
    assert api["client"].get(f"/api/v1/clients/{uuid4()}/deals").status_code == 404
    assert api["client"].get(url + "?page_size=101").status_code == 422


def test_archived_client_deals_remain_readable(api):
    api["create"]()
    row = api["data"]["client"]
    row.status = "archived"
    from datetime import datetime, timezone

    row.archived_at = datetime.now(timezone.utc)
    api["db"].flush()
    r = api["client"].get(f"/api/v1/clients/{row.id}/deals")
    assert r.status_code == 200 and r.json()["total"] == 1


@pytest.mark.parametrize(
    "path",
    [
        "/deals/options",
        "/deals/options/owners",
        "/clients/00000000-0000-0000-0000-000000000001/deals",
    ],
)
def test_lookup_routes_require_session(client, path):
    assert client.get("/api/v1" + path).status_code == 401


def test_mutation_labels_follow_updated_foreign_keys(api):
    row = api["create"]().json()
    url = f"/api/v1/deals/{row['id']}"
    headers = api["login"]("manager")
    result = api["client"].patch(
        url + "/stage", json={"stage_id": api["stage"]("won")}, headers=headers
    )
    assert (
        result.status_code == 200 and result.json()["stage_name"] == "Успешно закрыта"
    )
    body = {
        "client_id": str(api["data"]["other"].id),
        "owner_user_id": str(api["actors"]["manager"].id),
        "contact_id": str(api["data"]["other_contact"].id),
    }
    result = api["client"].patch(url, json=body, headers=headers)
    assert result.status_code == 200
    assert (
        result.json()["client_name"] == "Other"
        and result.json()["owner_name"] == "Manager"
    )
    assert result.json()["contact_first_name"] == "Other"
    assert (
        api["client"]
        .patch(url, json={"contact_id": None}, headers=headers)
        .json()["contact_first_name"]
        is None
    )
