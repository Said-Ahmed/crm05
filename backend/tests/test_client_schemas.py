from uuid import uuid4
import pytest
from pydantic import ValidationError
from app.modules.clients.schemas import (
    ClientCreate,
    ClientUpdate,
    ContactCreate,
    ContactUpdate,
)


@pytest.mark.parametrize("kind", ["company", "individual"])
def test_client_display_name_is_sufficient(kind):
    item = ClientCreate(client_type=kind, display_name="  Клиент  ")
    assert item.display_name == "Клиент"
    assert item.status == "potential"
    assert item.company_name is None


@pytest.mark.parametrize(
    "fields",
    [
        {"client_type": "lead"},
        {"display_name": "   "},
        {"display_name": "x" * 251},
        {"status": "archived"},
        {"status": "unknown"},
        {"email": "not-an-email"},
        {"website": "example.com"},
        {"country": "RU"},
        {"owner_user_id": str(uuid4())},
        {"created_by": str(uuid4())},
        {"archived_at": "2026-01-01T00:00:00Z"},
        {"phone": "1" * 51},
    ],
)
def test_client_create_rejects_invalid_fields(fields):
    with pytest.raises(ValidationError):
        ClientCreate.model_validate(
            dict(client_type="company", display_name="Client") | fields
        )


def test_partial_client_update():
    assert ClientUpdate().model_dump(exclude_unset=True) == {}
    assert ClientUpdate(email=None, notes=None).model_dump(exclude_unset=True) == {
        "email": None,
        "notes": None,
    }


@pytest.mark.parametrize("field", ["client_type", "display_name", "status"])
def test_client_update_required_not_nullable(field):
    with pytest.raises(ValidationError):
        ClientUpdate.model_validate({field: None})


@pytest.mark.parametrize(
    "fields",
    [
        {"first_name": ""},
        {"first_name": " "},
        {"first_name": "x" * 121},
        {"email": "bad"},
        {"client_id": "bad"},
        {"is_primary": None},
    ],
)
def test_contact_create_validation(fields):
    with pytest.raises(ValidationError):
        ContactCreate.model_validate({"first_name": "Name"} | fields)


def test_unlinked_contact_and_partial_update():
    assert ContactCreate(first_name="Имя").client_id is None
    assert ContactUpdate(client_id=None).model_dump(exclude_unset=True) == {
        "client_id": None
    }
    assert ContactUpdate().model_dump(exclude_unset=True) == {}
    for field in ("first_name", "is_primary"):
        with pytest.raises(ValidationError):
            ContactUpdate.model_validate({field: None})
