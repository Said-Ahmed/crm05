from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from app.modules.clients.models import Client, Contact
from app.modules.clients.schemas import ClientResponse, ContactResponse
from app.modules.users.models import User


@pytest.fixture
def creator(db_session):
    actor = User(
        email="client-creator@example.com",
        full_name="Creator",
        role="sales",
        password_hash="unused-in-model-tests",
    )
    db_session.add(actor)
    db_session.flush()
    return actor


@pytest.fixture
def client_record(db_session, creator):
    item = Client(client_type="company", display_name="Компания", created_by=creator.id)
    db_session.add(item)
    db_session.flush()
    return item


@pytest.mark.parametrize("kind", ["company", "individual"])
def test_models_and_responses(db_session, creator, kind):
    client = Client(client_type=kind, display_name="Клиент", created_by=creator.id)
    contact = Contact(first_name="Имя", client=client)
    db_session.add(client)
    db_session.flush()
    assert contact.client_id == client.id and client.contacts == [contact]
    assert client.status == "potential"
    assert client.created_at.tzinfo is not None
    assert client.updated_at.tzinfo is not None
    assert client.archived_at is None
    assert ClientResponse.model_validate(client).client_type == kind
    assert ContactResponse.model_validate(contact).client_id == client.id
    assert not {"website", "country", "owner_user_id"} & set(
        Client.__table__.columns.keys()
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"client_type": "invalid"},
        {"status": "invalid"},
        {"display_name": " "},
        {"status": "archived"},
        {"archived_at": datetime.now(timezone.utc)},
        {"created_by": uuid4()},
    ],
)
def test_client_database_constraints(db_session, creator, changes):
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(
                Client(
                    **(
                        dict(
                            client_type="company",
                            display_name="Client",
                            created_by=creator.id,
                        )
                        | changes
                    )
                )
            )
            db_session.flush()


def test_archive_pair(db_session, client_record):
    client_record.status = "archived"
    client_record.archived_at = datetime.now(timezone.utc)
    db_session.flush()
    assert ClientResponse.model_validate(client_record).status == "archived"


def test_primary_contact_index(db_session, client_record, creator):
    primary = Contact(first_name="First", client_id=client_record.id, is_primary=True)
    db_session.add(primary)
    db_session.flush()
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(
                Contact(
                    first_name="Second", client_id=client_record.id, is_primary=True
                )
            )
            db_session.flush()
    primary.archived_at = datetime.now(timezone.utc)
    db_session.flush()
    second = Contact(first_name="Second", client_id=client_record.id, is_primary=True)
    db_session.add(second)
    db_session.flush()
    # Another client can have its own primary contact.
    other = Client(
        client_type="individual", display_name="Other", created_by=creator.id
    )
    db_session.add(Contact(first_name="Third", client=other, is_primary=True))
    db_session.flush()
    # Restoring the old primary would violate the same index.
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            primary.archived_at = None
            db_session.flush()


def test_unlinked_and_secondary_contacts(db_session, client_record):
    rows = [
        Contact(first_name="Unlinked", is_primary=True),
        Contact(first_name="Also unlinked", is_primary=True),
        Contact(first_name="Secondary", client_id=client_record.id),
        Contact(first_name="Another secondary", client_id=client_record.id),
    ]
    db_session.add_all(rows)
    db_session.flush()
    assert rows[0].client is None
    assert rows[2].client_id == client_record.id


def test_fk_and_no_cascade_delete(db_session, client_record):
    db_session.add(Contact(first_name="Name", client=client_record))
    db_session.flush()
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(delete(Client).where(Client.id == client_record.id))
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(Contact(first_name="Orphan", client_id=uuid4()))
            db_session.flush()


def test_nonblank_contact_db(db_session):
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(Contact(first_name="  "))
            db_session.flush()
