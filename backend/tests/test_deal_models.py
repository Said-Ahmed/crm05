from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4
import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from app.modules.deals.models import Deal
from app.modules.deals.schemas import DealResponse
from app.modules.deals.validation import validate_amount
from app.modules.settings.models import CompanySettings
from app.modules.clients.models import Contact
from app.modules.auth.models import UserSession
from app.modules.auth.service import now
from app.core.security import token_hash


def raw_values(data, **values):
    return dict(
        id=uuid4(),
        title="Raw",
        client_id=data["client"].id,
        owner_user_id=data["owner"].id,
        stage_id=data["stage"].id,
        created_by=data["admin"].id,
        **values,
    )


def authorize(client, db, actor):
    token = str(uuid4())
    db.add(
        UserSession(
            user_id=actor.id,
            session_token_hash=token_hash(token),
            expires_at=now() + timedelta(minutes=10),
        )
    )
    db.flush()
    client.cookies.set("crm_session", token)
    return {"X-CSRF-Token": client.post("/api/v1/auth/csrf").json()["csrf_token"]}


def test_relations_decimal_dates_and_response(db_session, deal_data):
    data = deal_data
    row = data["make"](
        contact_id=data["contact"].id,
        amount=Decimal("1234567890.12"),
        expected_close_date=date(2026, 12, 20),
        description="Описание",
        closed_at=datetime(2026, 11, 29, 13, tzinfo=timezone(timedelta(hours=3))),
        lost_reason="Причина",
    )
    db_session.refresh(row)
    assert row.client.id == data["client"].id and row.contact.id == data["contact"].id
    assert row.owner.id == data["owner"].id and row.creator.id == data["admin"].id
    assert row.stage.id == data["stage"].id
    assert row.amount == Decimal("1234567890.12") and isinstance(row.amount, Decimal)
    assert row.currency == "RUB" and row.archived_at is None
    assert row.closed_at == datetime(2026, 11, 29, 10, tzinfo=timezone.utc)
    response = DealResponse.model_validate(row).model_dump(mode="json")
    assert response["amount"] == "1234567890.12" and response["currency"] == "RUB"
    assert response["expected_close_date"] == "2026-12-20"
    assert not {"deleted_at", "probability"} & response.keys()
    assert (
        Deal.__table__.c.amount.type.precision == 15
        and Deal.__table__.c.amount.type.scale == 2
    )
    assert Deal.__table__.c.closed_at.type.timezone


def test_optional_contact_zero_and_different_owners(db_session, deal_data):
    first = deal_data["make"]()
    second = deal_data["make"](owner_user_id=deal_data["admin"].id, currency="EUR")
    db_session.refresh(first)
    assert first.amount == Decimal("0.00") and first.contact_id is None
    assert (
        first.client_id == second.client_id
        and first.owner_user_id != second.owner_user_id
    )
    assert first.currency == "RUB" and second.currency == "EUR"


def test_company_default_applies_to_orm_and_sql_without_changing_existing_deals(
    db_session, deal_data
):
    first = deal_data["make"]()
    db_session.execute(
        update(CompanySettings)
        .where(CompanySettings.id == 1)
        .values(default_currency="USD")
    )
    second = deal_data["make"]()
    explicit = deal_data["make"](currency="EUR")
    values = raw_values(deal_data)
    db_session.execute(Deal.__table__.insert().values(**values))
    db_session.expire_all()
    assert (
        first.currency == "RUB"
        and second.currency == "USD"
        and explicit.currency == "EUR"
    )
    assert db_session.get(Deal, values["id"]).currency == "USD"


@pytest.mark.parametrize(
    "field", ["client_id", "owner_user_id", "stage_id", "created_by"]
)
def test_required_references_not_null(db_session, deal_data, field):
    values = raw_values(deal_data)
    values[field] = None
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(Deal.__table__.insert().values(**values))


@pytest.mark.parametrize(
    "field", ["client_id", "owner_user_id", "stage_id", "created_by"]
)
def test_foreign_keys(db_session, deal_data, field):
    values = raw_values(deal_data)
    values[field] = uuid4()
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(Deal.__table__.insert().values(**values))


@pytest.mark.parametrize("contact_key", ["other_contact", "unlinked"])
def test_contact_must_belong_to_client(db_session, deal_data, contact_key):
    with pytest.raises(IntegrityError) as caught:
        with db_session.begin_nested():
            deal_data["make"](contact_id=deal_data[contact_key].id)
    assert caught.value.orig.diag.constraint_name == "fk_deals_contact_client_contacts"


def test_composite_fk_prevents_later_contact_reassignment(db_session, deal_data):
    deal_data["make"](contact_id=deal_data["contact"].id)
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(
                update(Contact)
                .where(Contact.id == deal_data["contact"].id)
                .values(client_id=deal_data["other"].id)
            )


@pytest.mark.parametrize("target", [None, "other"])
def test_contact_api_returns_domain_conflict_for_linked_contact(
    db_client, db_session, deal_data, target
):
    deal_data["make"](contact_id=deal_data["contact"].id)
    headers = authorize(db_client, db_session, deal_data["admin"])
    response = db_client.patch(
        f"/api/v1/contacts/{deal_data['contact'].id}",
        headers=headers,
        json={"client_id": str(deal_data[target].id) if target else None},
    )
    assert (
        response.status_code == 409
        and response.json()["error"]["code"] == "CONTACT_IN_USE"
    )
    db_session.refresh(deal_data["contact"])
    assert deal_data["contact"].client_id == deal_data["client"].id


@pytest.mark.parametrize(
    "value",
    [1.1, True, Decimal("-0.01"), "NaN", "Infinity", "1.001", "10000000000000", "bad"],
)
def test_money_validation_rejects_invalid_values(value):
    with pytest.raises(ValueError):
        Deal(amount=value)


@pytest.mark.parametrize("value", [Decimal("0.00"), "9999999999999.99", 12, "1.2300"])
def test_money_validation_accepts_exact_values(value):
    assert isinstance(validate_amount(value), Decimal)


@pytest.mark.parametrize("amount", ["-0.01", "NaN", "10000000000000"])
def test_database_money_constraints(db_session, deal_data, amount):
    values = raw_values(deal_data, amount=Decimal(amount))
    with pytest.raises(DBAPIError):
        with db_session.begin_nested():
            db_session.execute(Deal.__table__.insert().values(**values))


@pytest.mark.parametrize("currency", ["GBP", "ZZZ", "rub", "R", ""])
def test_currency_rejected_in_python_and_database(db_session, deal_data, currency):
    with pytest.raises(ValueError):
        Deal(currency=currency)
    values = raw_values(deal_data, currency=currency)
    with pytest.raises(DBAPIError):
        with db_session.begin_nested():
            db_session.execute(Deal.__table__.insert().values(**values))


def test_missing_settings_never_silently_falls_back(db_session, deal_data):
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(text("DELETE FROM company_settings"))
            db_session.execute(Deal.__table__.insert().values(**raw_values(deal_data)))


def test_datetime_requires_timezone_and_normalizes_utc():
    for field in ("closed_at", "archived_at"):
        with pytest.raises(ValueError):
            Deal(**{field: datetime(2026, 11, 29)})
        value = datetime(2026, 11, 29, 15, tzinfo=timezone(timedelta(hours=3)))
        assert getattr(Deal(**{field: value}), field) == datetime(
            2026, 11, 29, 12, tzinfo=timezone.utc
        )


def test_stage_deactivation_counts_archived_deals_and_preserves_state(
    db_client, db_session, deal_data
):
    from app.modules.audit.models import AuditLog

    deal_data["make"]()
    deal_data["make"](archived_at=now())
    headers = authorize(db_client, db_session, deal_data["admin"])
    response = db_client.post(
        f"/api/v1/deal-stages/{deal_data['stage'].id}/deactivate", headers=headers
    )
    assert (
        response.status_code == 409
        and response.json()["error"]["code"] == "STAGE_IN_USE"
    )
    assert "2" in response.json()["error"]["message"]
    db_session.refresh(deal_data["stage"])
    assert deal_data["stage"].is_active
    assert (
        db_session.scalar(
            select(AuditLog.id).where(AuditLog.action == "deal_stage.deactivated")
        )
        is None
    )


def test_cannot_assign_inactive_stage(db_client, db_session, deal_data):
    headers = authorize(db_client, db_session, deal_data["admin"])
    assert (
        db_client.post(
            f"/api/v1/deal-stages/{deal_data['stage'].id}/deactivate", headers=headers
        ).status_code
        == 200
    )
    with pytest.raises(IntegrityError) as caught:
        with db_session.begin_nested():
            deal_data["make"]()
    assert caught.value.orig.diag.constraint_name == "deal_stage_must_be_active"


def test_existing_deal_cannot_move_to_inactive_stage(db_client, db_session, deal_data):
    row = deal_data["make"]()
    headers = authorize(db_client, db_session, deal_data["admin"])
    assert (
        db_client.post(
            f"/api/v1/deal-stages/{deal_data['second'].id}/deactivate", headers=headers
        ).status_code
        == 200
    )
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(
                update(Deal)
                .where(Deal.id == row.id)
                .values(stage_id=deal_data["second"].id)
            )
