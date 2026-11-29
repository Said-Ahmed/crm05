from datetime import timedelta
import pytest
from sqlalchemy import func, select
from app.modules.auth.service import now
from app.modules.clients.models import Client
from app.modules.audit.models import AuditLog
from test_client_api import client_actor, create, csrf


@pytest.fixture
def records(db_session, db_client, client_actor):
    actor, token = client_actor()
    db_client.cookies.set("crm_session", token)
    timestamp = now()
    rows = [
        Client(
            client_type="company",
            display_name="Acme_100%\\warehouse",
            company_name="OrganizationAlias",
            status="active",
            created_by=actor.id,
            created_at=timestamp,
        ),
        Client(
            client_type="individual",
            display_name="Person",
            first_name="Иван",
            last_name="Петров",
            phone="+7 (321) 555-00-99",
            email="Contact@example.com",
            tax_id="7700123456",
            status="potential",
            created_by=actor.id,
            created_at=timestamp + timedelta(seconds=1),
        ),
        Client(
            client_type="company",
            display_name="Archived",
            status="archived",
            archived_at=timestamp,
            created_by=actor.id,
            created_at=timestamp + timedelta(seconds=2),
        ),
        Client(
            client_type="company",
            display_name="Other",
            status="regular",
            created_by=actor.id,
            created_at=timestamp + timedelta(seconds=3),
        ),
    ]
    db_session.add_all(rows)
    db_session.commit()
    return actor, rows


@pytest.mark.parametrize(
    "term,index",
    [
        ("acme", 0),
        ("organizationalias", 0),
        ("иван", 1),
        ("ПЕТРОВ", 1),
        ("иван петров", 1),
        ("321", 1),
        ("CONTACT@EXAMPLE", 1),
        ("12345", 1),
        ("%", 0),
        ("_", 0),
        ("\\", 0),
    ],
)
def test_search(db_client, records, term, index):
    response = db_client.get("/api/v1/clients", params={"q": term})
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["id"] == str(records[1][index].id)


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
def test_combined_filters(db_session, db_client, records, role):
    actor, rows = records
    actor.role = role
    db_session.commit()
    result = db_client.get(
        "/api/v1/clients",
        params={
            "client_type": "company",
            "status": "active",
            "q": "ACME",
            "page_size": 1,
        },
    ).json()
    assert result["total"] == 1 and result["items"][0]["id"] == str(rows[0].id)
    assert (
        db_client.get("/api/v1/clients", params={"status": "archived"}).json()["total"]
        == 1
    )
    assert (
        db_client.get(
            "/api/v1/clients", params={"client_type": "individual", "status": "active"}
        ).json()["total"]
        == 0
    )
    page = db_client.get(
        "/api/v1/clients", params={"client_type": "company", "page_size": 1, "page": 4}
    ).json()
    assert page["total"] == 3 and page["items"] == []


def test_empty_and_injection(db_client, records):
    assert db_client.get("/api/v1/clients", params={"q": "   "}).json()["total"] == 4
    assert (
        db_client.get("/api/v1/clients", params={"q": "' OR 1=1 --"}).json()["total"]
        == 0
    )


@pytest.mark.parametrize(
    "query",
    [
        {"status": "invalid"},
        {"client_type": "lead"},
        {"sort_by": "password_hash"},
        {"sort_by": "display_name; DROP TABLE clients"},
        {"sort_order": "invalid"},
        {"q": "x" * 321},
        {"page_size": 101},
        {"page_size": -1},
    ],
)
def test_invalid_parameters(db_client, records, query):
    assert db_client.get("/api/v1/clients", params=query).status_code == 422


@pytest.mark.parametrize("sort_by", ["display_name", "created_at", "email"])
@pytest.mark.parametrize("direction", ["asc", "desc"])
def test_sort(db_client, records, sort_by, direction):
    rows = records[1]
    items = db_client.get(
        "/api/v1/clients", params={"sort_by": sort_by, "sort_order": direction}
    ).json()["items"]
    if sort_by == "email":
        assert items[0]["id"] == str(rows[1].id)
        assert all(item["email"] is None for item in items[1:])
    else:
        expected = sorted(
            rows, key=lambda row: getattr(row, sort_by), reverse=direction == "desc"
        )
        assert [item["id"] for item in items] == [str(row.id) for row in expected]


def test_sort_ties(db_session, db_client, records):
    for row in records[1]:
        row.display_name = "Same"
    db_session.commit()
    ids = [
        db_client.get(
            "/api/v1/clients",
            params={"sort_by": "display_name", "page_size": 1, "page": page},
        ).json()["items"][0]["id"]
        for page in range(1, 5)
    ]
    assert ids == sorted(str(row.id) for row in records[1])


def check(client, body):
    return client.post(
        "/api/v1/clients/check-duplicates", headers=csrf(client), json=body
    )


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
def test_duplicates_and_warning(db_session, db_client, client_actor, role):
    _, token = client_actor(role)
    db_client.cookies.set("crm_session", token)
    first = create(
        db_client,
        display_name="Acme Name",
        email="info@example.com",
        phone="+7 (999) 123-45-67",
        tax_id="77 123",
    ).json()
    assert first["duplicate_warning"] is None
    match = check(
        db_client,
        {
            "display_name": " acme   name ",
            "email": "INFO@example.com",
            "phone": "79991234567",
            "tax_id": "77123",
        },
    )
    assert match.status_code == 200, match.text
    assert match.json()["total"] == 1
    candidate = match.json()["items"][0]
    assert candidate["id"] == first["id"]
    assert set(candidate["matched_fields"]) == {
        "display_name",
        "email",
        "phone",
        "tax_id",
    }
    email_only = check(
        db_client, {"display_name": "Different name", "email": "INFO@example.com"}
    ).json()
    assert email_only["items"][0]["display_name"] == "Acme Name"
    assert email_only["items"][0]["matched_fields"] == ["email"]
    assert (
        check(
            db_client, {"email": "INFO@example.com", "exclude_client_id": first["id"]}
        ).json()["total"]
        == 0
    )
    second = create(db_client, display_name="Acme Name")
    assert second.status_code == 201
    assert second.json()["id"] != first["id"]
    assert second.json()["duplicate_warning"]["total"] == 1
    updated = db_client.patch(
        f"/api/v1/clients/{second.json()['id']}",
        headers=csrf(db_client),
        json={"notes": "Updated"},
    )
    assert updated.status_code == 200
    assert updated.json()["duplicate_warning"]["items"][0]["id"] == first["id"]
    assert db_session.scalar(select(func.count()).select_from(Client)) == 2
    assert db_session.scalar(select(func.count()).select_from(AuditLog)) == 3


def test_no_blank_duplicates(db_client, records):
    assert check(db_client, {}).json() == {"items": [], "total": 0}
    assert check(db_client, {"phone": " - () +", "tax_id": "  "}).json()["total"] == 0


def test_archived_and_bounded_duplicates(db_session, db_client, records):
    actor, rows = records
    rows[2].phone = "+7 999 123"
    db_session.flush()
    assert check(db_client, {"phone": "7999123"}).json()["items"][0]["id"] == str(
        rows[2].id
    )
    db_session.add_all(
        [
            Client(client_type="company", display_name="Duplicate", created_by=actor.id)
            for _ in range(25)
        ]
    )
    db_session.commit()
    response = check(db_client, {"display_name": "Duplicate"}).json()
    assert response["total"] == 25 and len(response["items"]) == 20


def test_duplicate_check_protection(client, db_client, records):
    assert check(client, {"display_name": "Acme"}).status_code == 401
    assert (
        db_client.post("/api/v1/clients/check-duplicates", json={}).status_code == 403
    )
    assert check(db_client, {"email": "bad"}).status_code == 422
    assert check(db_client, {"exclude_client_id": "bad"}).status_code == 422
