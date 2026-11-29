from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4
import pytest
from sqlalchemy import func, select, update
from app.core.security import token_hash
from app.modules.auth.models import UserSession
from app.modules.audit.models import AuditLog
from app.modules.deals.models import Deal, DealStage, DealStageHistory
from app.modules.settings.models import CompanySettings
from app.modules.users.models import User


@pytest.fixture
def api(db_client, db_session, deal_data):
    data = deal_data
    manager = User(
        email=f"{uuid4()}@example.com",
        full_name="Manager",
        role="manager",
        password_hash="test-only",
    )
    other = User(
        email=f"{uuid4()}@example.com",
        full_name="Other sales",
        role="sales",
        password_hash="test-only",
    )
    db_session.add_all([manager, other])
    db_session.flush()
    actors = dict(
        admin=data["admin"], manager=manager, sales=data["owner"], other=other
    )

    def login(role="sales"):
        actor = actors[role]
        token = str(uuid4())
        db_session.add(
            UserSession(
                user_id=actor.id,
                session_token_hash=token_hash(token),
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
            )
        )
        db_session.flush()
        db_client.cookies.set("crm_session", token)
        return {
            "X-CSRF-Token": db_client.post("/api/v1/auth/csrf").json()["csrf_token"]
        }

    def create(role="sales", **changes):
        payload = dict(
            title="Точная сделка",
            client_id=str(data["client"].id),
            amount="1234567890.12",
        )
        payload.update(changes)
        return db_client.post("/api/v1/deals", json=payload, headers=login(role))

    def stage(code):
        return str(
            db_session.scalar(select(DealStage.id).where(DealStage.code == code))
        )

    return dict(
        data=data,
        db=db_session,
        client=db_client,
        actors=actors,
        login=login,
        create=create,
        stage=stage,
    )


def audit_count(api, action):
    return api["db"].scalar(
        select(func.count()).select_from(AuditLog).where(AuditLog.action == action)
    )


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
def test_create_defaults_and_initial_history(api, role):
    r = api["create"](role)
    assert r.status_code == 201, r.text
    row = r.json()
    assert row["currency"] == "RUB" and row["amount"] == "1234567890.12"
    assert row["owner_user_id"] == row["created_by"] == str(api["actors"][role].id)
    assert row["stage_id"] == api["stage"]("new") and row["closed_at"] is None
    h = api["client"].get(f"/api/v1/deals/{row['id']}/stage-history").json()
    assert h["total"] == 1 and h["items"][0]["previous_stage_id"] is None
    assert (
        h["items"][0]["new_stage_id"] == row["stage_id"]
        and h["items"][0]["changed_by"] == row["created_by"]
    )
    assert audit_count(api, "deal.created") == 1


def test_default_currency_and_explicit_override(api):
    api["db"].execute(update(CompanySettings).values(default_currency="USD"))
    assert api["create"]().json()["currency"] == "USD"
    assert api["create"](currency="EUR").json()["currency"] == "EUR"


@pytest.mark.parametrize("role", ["admin", "manager"])
def test_privileged_owner_assignment(api, role):
    r = api["create"](role, owner_user_id=str(api["actors"]["other"].id))
    assert r.status_code == 201
    h = api["login"](role)
    r = api["client"].patch(
        f"/api/v1/deals/{r.json()['id']}",
        json={"owner_user_id": str(api["actors"]["sales"].id)},
        headers=h,
    )
    assert r.status_code == 200 and r.json()["owner_user_id"] == str(
        api["actors"]["sales"].id
    )


def test_sales_cannot_assign_and_loses_access_after_reassignment(api):
    assert (
        api["create"](owner_user_id=str(api["actors"]["other"].id)).status_code == 403
    )
    row = api["create"]().json()
    url = f"/api/v1/deals/{row['id']}"
    assert (
        api["client"]
        .patch(
            url, json={"owner_user_id": row["owner_user_id"]}, headers=api["login"]()
        )
        .status_code
        == 403
    )
    assert (
        api["client"]
        .patch(
            url,
            json={"owner_user_id": str(api["actors"]["other"].id)},
            headers=api["login"]("manager"),
        )
        .status_code
        == 200
    )
    api["login"]()
    assert api["client"].get(url).status_code == 404
    assert api["client"].get("/api/v1/deals").json()["total"] == 0


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
def test_detail_and_list_scope(api, role):
    own = api["create"]().json()
    other = api["create"]("other").json()
    api["login"](role)
    body = api["client"].get("/api/v1/deals?page_size=1").json()
    assert body["total"] == (1 if role == "sales" else 2)
    assert len(body["items"]) == 1
    assert api["client"].get(f"/api/v1/deals/{own['id']}").status_code == 200
    assert api["client"].get(f"/api/v1/deals/{other['id']}").status_code == (
        404 if role == "sales" else 200
    )
    assert api["client"].get(
        "/api/v1/deals", params={"owner_user_id": str(api["actors"]["other"].id)}
    ).json()["total"] == (0 if role == "sales" else 1)


@pytest.mark.parametrize(
    "method,path",
    [("get", ""), ("get", "/stage-history"), ("patch", ""), ("patch", "/stage")],
)
def test_sales_foreign_is_indistinguishable_from_missing(api, method, path):
    foreign = api["create"]("other").json()["id"]
    headers = api["login"]()
    kwargs = {"headers": headers}
    if method == "patch":
        kwargs["json"] = (
            {"stage_id": api["stage"]("won")} if path else {"title": "Hacked"}
        )
    responses = [
        getattr(api["client"], method)(f"/api/v1/deals/{id}{path}", **kwargs)
        for id in (foreign, uuid4())
    ]
    assert [r.status_code for r in responses] == [404, 404]
    assert responses[0].json() == responses[1].json()


@pytest.mark.parametrize(
    "payload",
    [
        {"title": "  "},
        {"amount": -1},
        {"amount": 1.1},
        {"amount": True},
        {"amount": "NaN"},
        {"amount": "Infinity"},
        {"amount": "1.001"},
        {"amount": "10000000000000"},
        {"currency": "rub"},
        {"currency": "GBP"},
        {"currency": None},
        {"stage_id": None},
        {"owner_user_id": None},
        {"created_by": str(uuid4())},
        {"closed_at": "2026-11-29T00:00:00Z"},
        {"probability": 90},
        {"archived_at": None},
    ],
)
def test_create_validation_no_side_effects(api, payload):
    r = api["create"](**payload)
    assert r.status_code == 422, r.text
    assert audit_count(api, "deal.created") == 0
    assert api["db"].scalar(select(func.count()).select_from(DealStageHistory)) == 0


def test_links_and_active_owner_validation(api):
    data = api["data"]
    assert api["create"](contact_id=str(data["other_contact"].id)).status_code == 409
    assert api["create"](contact_id=str(data["unlinked"].id)).status_code == 409
    assert api["create"](contact_id=str(uuid4())).status_code == 404
    assert api["create"](client_id=str(uuid4())).status_code == 404
    assert api["create"]("admin", owner_user_id=str(uuid4())).status_code == 404
    api["actors"]["other"].is_active = False
    api["db"].flush()
    assert (
        api["create"]("admin", owner_user_id=str(api["actors"]["other"].id)).json()[
            "error"
        ]["code"]
        == "OWNER_INACTIVE"
    )
    data["contact"].archived_at = datetime.now(timezone.utc)
    api["db"].flush()
    assert (
        api["create"](contact_id=str(data["contact"].id)).json()["error"]["code"]
        == "CONTACT_ARCHIVED"
    )
    data["client"].status = "archived"
    data["client"].archived_at = datetime.now(timezone.utc)
    api["db"].flush()
    assert api["create"]().json()["error"]["code"] == "CLIENT_ARCHIVED"


def test_patch_validates_combined_contact_and_client_and_noop(api):
    data = api["data"]
    row = api["create"](contact_id=str(data["contact"].id)).json()
    url = f"/api/v1/deals/{row['id']}"
    headers = api["login"]()
    assert (
        api["client"]
        .patch(url, json={"client_id": str(data["other"].id)}, headers=headers)
        .status_code
        == 409
    )
    r = api["client"].patch(
        url,
        json={
            "client_id": str(data["other"].id),
            "contact_id": str(data["other_contact"].id),
            "amount": "0.01",
            "currency": "EUR",
            "description": " New ",
        },
        headers=headers,
    )
    assert (
        r.status_code == 200
        and r.json()["description"] == "New"
        and r.json()["amount"] == "0.01"
    )
    assert audit_count(api, "deal.updated") == 1
    assert api["client"].patch(url, json={}, headers=headers).status_code == 200
    assert audit_count(api, "deal.updated") == 1
    assert (
        api["client"]
        .patch(
            url,
            json={"contact_id": None, "description": None, "expected_close_date": None},
            headers=headers,
        )
        .status_code
        == 200
    )


@pytest.mark.parametrize(
    "payload",
    [
        {"title": None},
        {"amount": None},
        {"client_id": None},
        {"currency": None},
        {"stage_id": str(uuid4())},
        {"lost_reason": "X"},
        {"closed_at": None},
        {"created_by": str(uuid4())},
    ],
)
def test_patch_rejects_required_nulls_and_server_fields(api, payload):
    row = api["create"]().json()
    assert (
        api["client"]
        .patch(f"/api/v1/deals/{row['id']}", json=payload, headers=api["login"]())
        .status_code
        == 422
    )


@pytest.mark.parametrize("code", ["won", "lost"])
def test_terminal_creation_obeys_closure_rules(api, code):
    kwargs = dict(stage_id=api["stage"](code))
    if code == "lost":
        assert api["create"](**kwargs).json()["error"]["code"] == "LOST_REASON_REQUIRED"
        kwargs["lost_reason"] = "  Бюджет  "
    r = api["create"](**kwargs)
    assert r.status_code == 201 and r.json()["closed_at"]
    assert r.json()["lost_reason"] == ("Бюджет" if code == "lost" else None)


@pytest.mark.parametrize(
    "query",
    [
        {"page": 0},
        {"page_size": 101},
        {"sort_by": "password_hash"},
        {"sort_order": "x"},
        {"currency": "ZZZ"},
        {"amount_min": "NaN"},
        {"amount_min": "0.001"},
        {"amount_min": "-1"},
        {"amount_min": "10", "amount_max": "1"},
        {"date_from": "2026-12-01", "date_to": "2026-11-01"},
    ],
)
def test_list_invalid_filters(api, query):
    api["login"]()
    assert api["client"].get("/api/v1/deals", params=query).status_code == 422


def test_list_filters_search_pagination_and_decimal_boundaries(api):
    data = api["data"]
    a = api["create"](title="100%_ точно", amount="10.01", currency="EUR").json()
    api["create"](
        title="Other",
        amount="10.02",
        currency="USD",
        client_id=str(data["other"].id),
        stage_id=api["stage"]("negotiation"),
    )
    api["db"].execute(
        update(Deal)
        .where(Deal.id == a["id"])
        .values(
            created_at=datetime(2026, 11, 29, 23, 59, 59, 999999, tzinfo=timezone.utc)
        )
    )
    params = dict(
        q="%_",
        client_id=str(data["client"].id),
        owner_user_id=str(data["owner"].id),
        stage_id=api["stage"]("new"),
        currency="EUR",
        date_from="2026-11-29",
        date_to="2026-11-29",
        amount_min="10.01",
        amount_max="10.01",
    )
    r = api["client"].get("/api/v1/deals", params=params).json()
    assert r["total"] == 1 and r["items"][0]["id"] == a["id"]
    assert (
        api["client"].get("/api/v1/deals", params={"q": "not found"}).json()["total"]
        == 0
    )
    r = (
        api["client"]
        .get(
            "/api/v1/deals",
            params={
                "sort_by": "amount",
                "sort_order": "asc",
                "page_size": 1,
                "page": 2,
            },
        )
        .json()
    )
    assert r["total"] == 2 and r["items"][0]["amount"] == "10.02"
    assert api["client"].get("/api/v1/deals?page=99").json()["items"] == []


@pytest.mark.parametrize(
    "path,method",
    [
        ("", "post"),
        ("/00000000-0000-0000-0000-000000000001", "patch"),
        ("/00000000-0000-0000-0000-000000000001/stage", "patch"),
        ("/00000000-0000-0000-0000-000000000001/archive", "post"),
    ],
)
def test_mutations_require_csrf(api, path, method):
    api["login"]()
    r = getattr(api["client"], method)("/api/v1/deals" + path, json={})
    assert r.status_code == 403


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/00000000-0000-0000-0000-000000000001",
        "/00000000-0000-0000-0000-000000000001/stage-history",
    ],
)
def test_reads_require_session(client, path):
    assert client.get("/api/v1/deals" + path).status_code == 401


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
def test_stage_workflow_and_history(api, role):
    row = api["create"]().json()
    url = f"/api/v1/deals/{row['id']}"
    h = api["login"](role)
    r = api["client"].patch(
        url + "/stage", json={"stage_id": api["stage"]("negotiation")}, headers=h
    )
    assert r.status_code == 200 and r.json()["closed_at"] is None
    r = api["client"].patch(
        url + "/stage", json={"stage_id": api["stage"]("won")}, headers=h
    )
    assert (
        r.status_code == 200
        and r.json()["closed_at"]
        and r.json()["lost_reason"] is None
    )
    closed = r.json()["closed_at"]
    r = api["client"].patch(
        url + "/stage", json={"stage_id": api["stage"]("won")}, headers=h
    )
    assert r.status_code == 200 and r.json()["closed_at"] == closed
    assert audit_count(api, "deal.stage_changed") == 2
    history = api["client"].get(url + "/stage-history?page_size=2").json()
    assert history["total"] == 3 and len(history["items"]) == 2
    assert history["items"][1]["previous_stage_id"] == api["stage"]("new")
    assert history["items"][1]["new_stage_id"] == api["stage"]("negotiation")
    assert history["items"][1]["changed_by"] == str(api["actors"][role].id)
    assert api["client"].get(url + "/stage-history?page=99").json()["items"] == []
    assert api["client"].patch(
        url + "/stage", json={"stage_id": api["stage"]("new")}, headers=h
    ).status_code == (403 if role == "sales" else 200)


@pytest.mark.parametrize("reason", [None, "", "   "])
def test_loss_requires_nonblank_reason_and_preserves_state(api, reason):
    row = api["create"]().json()
    url = f"/api/v1/deals/{row['id']}"
    r = api["client"].patch(
        url + "/stage",
        json={"stage_id": api["stage"]("lost"), "lost_reason": reason},
        headers=api["login"](),
    )
    assert r.status_code == 422
    after = api["client"].get(url).json()
    assert after["stage_id"] == row["stage_id"] and after["closed_at"] is None
    assert api["client"].get(url + "/stage-history").json()["total"] == 1
    assert audit_count(api, "deal.stage_changed") == 0


def test_loss_reopening_and_reason_history(api):
    row = api["create"]().json()
    url = f"/api/v1/deals/{row['id']}"
    r = api["client"].patch(
        url + "/stage",
        json={"stage_id": api["stage"]("lost"), "lost_reason": " Бюджет "},
        headers=api["login"](),
    )
    assert (
        r.status_code == 200
        and r.json()["lost_reason"] == "Бюджет"
        and r.json()["closed_at"]
    )
    assert (
        api["client"]
        .patch(
            url + "/stage",
            json={"stage_id": api["stage"]("lost"), "lost_reason": "Другая"},
            headers=api["login"](),
        )
        .status_code
        == 409
    )
    assert (
        api["client"]
        .patch(
            url + "/stage",
            json={"stage_id": api["stage"]("new")},
            headers=api["login"](),
        )
        .status_code
        == 403
    )
    r = api["client"].patch(
        url + "/stage",
        json={"stage_id": api["stage"]("new")},
        headers=api["login"]("manager"),
    )
    assert (
        r.status_code == 200
        and r.json()["closed_at"] is None
        and r.json()["lost_reason"] is None
    )
    history = api["client"].get(url + "/stage-history").json()["items"]
    assert (
        len(history) == 3
        and history[1]["reason"] == "Бюджет"
        and history[2]["reason"] is None
    )
    assert history[2]["previous_stage_id"] == api["stage"]("lost")
    logs = (
        api["db"]
        .scalars(
            select(AuditLog)
            .where(AuditLog.action == "deal.stage_changed")
            .order_by(AuditLog.created_at, AuditLog.id)
        )
        .all()
    )
    assert any(
        log.old_values["lost_reason"] == "Бюджет"
        and log.new_values["closed_at"] is None
        for log in logs
    )


def test_stage_validation_and_history_cannot_be_changed(api):
    row = api["create"]().json()
    url = f"/api/v1/deals/{row['id']}"
    h = api["login"]("admin")
    assert (
        api["client"]
        .patch(url + "/stage", json={"stage_id": str(uuid4())}, headers=h)
        .status_code
        == 404
    )
    assert (
        api["client"]
        .post(
            f"/api/v1/deal-stages/{api['stage']('negotiation')}/deactivate", headers=h
        )
        .status_code
        == 200
    )
    r = api["client"].patch(
        url + "/stage", json={"stage_id": api["stage"]("negotiation")}, headers=h
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "STAGE_INACTIVE"
    assert api["create"](stage_id=api["stage"]("negotiation")).status_code == 409
    h = api["login"]("admin")
    assert (
        api["client"]
        .patch(
            url + "/stage",
            json={"stage_id": api["stage"]("won"), "lost_reason": "extra"},
            headers=h,
        )
        .status_code
        == 422
    )
    assert api["client"].delete(url + "/stage-history", headers=h).status_code == 405
    assert (
        api["client"].patch(url + "/stage-history", json={}, headers=h).status_code
        == 405
    )


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
def test_archive_role_idempotence_and_readability(api, role):
    row = api["create"]().json()
    url = f"/api/v1/deals/{row['id']}"
    h = api["login"](role)
    r = api["client"].post(url + "/archive", headers=h)
    if role == "sales":
        assert r.status_code == 403 and audit_count(api, "deal.archived") == 0
        return
    assert r.status_code == 200 and r.json()["archived_at"]
    assert (
        api["client"].post(url + "/archive", headers=h).json()["archived_at"]
        == r.json()["archived_at"]
    )
    assert audit_count(api, "deal.archived") == 1
    assert (
        api["client"]
        .patch(url, json={"title": "Changed"}, headers=h)
        .json()["error"]["code"]
        == "DEAL_ARCHIVED"
    )
    assert (
        api["client"]
        .patch(url + "/stage", json={"stage_id": api["stage"]("won")}, headers=h)
        .json()["error"]["code"]
        == "DEAL_ARCHIVED"
    )
    assert api["client"].get(url).status_code == 200
    assert api["client"].get("/api/v1/deals").json()["total"] == 1
    assert api["client"].get(url + "/stage-history").json()["total"] == 1
    api["login"]()
    assert api["client"].get(url).status_code == 200


def test_audit_failure_rolls_back_deal_stage_and_history(api, monkeypatch):
    from app.modules.deals import repository

    row = api["create"]().json()
    url = f"/api/v1/deals/{row['id']}"
    headers = api["login"]()
    # Establish the prior successful request independently of the failing one.
    api["db"].commit()

    def fail(*args, **kwargs):
        raise RuntimeError("injected audit failure")

    monkeypatch.setattr(repository, "audit", fail)
    assert (
        api["client"]
        .patch(url + "/stage", json={"stage_id": api["stage"]("won")}, headers=headers)
        .status_code
        == 500
    )
    api["db"].rollback()
    assert api["client"].get(url).json()["stage_id"] == row["stage_id"]
    assert api["client"].get(url + "/stage-history").json()["total"] == 1
    assert audit_count(api, "deal.stage_changed") == 0


def test_revoked_session_and_configured_page_size(api, monkeypatch):
    from app.core.config import get_settings

    api["login"]()
    monkeypatch.setattr(get_settings(), "max_page_size", 5)
    assert api["client"].get("/api/v1/deals?page_size=6").status_code == 422
    api["db"].execute(update(UserSession).values(revoked_at=datetime.now(timezone.utc)))
    assert api["client"].get("/api/v1/deals?page_size=5").status_code == 401
