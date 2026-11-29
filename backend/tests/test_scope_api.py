from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from fastapi import Depends
from sqlalchemy import Column, MetaData, String, Table, Uuid, func, select, text, update
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import DomainError
from app.core.permissions import ownership_filter, require_record_access
from app.core.security import token_hash
from app.modules.auth.dependencies import current_user, require_roles
from app.modules.auth.router import verify_csrf
from app.modules.auth.models import UserSession
from app.modules.auth.service import now
from app.modules.users.models import Role, User

# Independent metadata: these tables never enter application migrations.
metadata = MetaData()
deals = Table(
    "scope_deals",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("owner_user_id", Uuid),
    Column("title", String),
)
related = Table(
    "scope_related",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("deal_id", Uuid),
    Column("title", String),
)


@pytest.fixture
def scope_data(db_session, app):
    db_session.execute(
        text(
            "CREATE TEMP TABLE scope_deals (id uuid PRIMARY KEY, owner_user_id uuid, title text) ON COMMIT DROP"
        )
    )
    db_session.execute(
        text(
            "CREATE TEMP TABLE scope_related (id uuid PRIMARY KEY, deal_id uuid, title text) ON COMMIT DROP"
        )
    )
    actors = {}
    tokens = {}
    for role in ("admin", "manager", "sales", "other"):
        actor = User(
            email=f"{role}@example.com",
            full_name=role,
            role="sales" if role == "other" else role,
            password_hash="unused-in-session-test",
        )
        db_session.add(actor)
        db_session.flush()
        token = str(uuid4())
        db_session.add(
            UserSession(
                user_id=actor.id,
                session_token_hash=token_hash(token),
                expires_at=now() + timedelta(minutes=10),
            )
        )
        actors[role] = actor
        tokens[role] = token
    own, foreign, unlinked = uuid4(), uuid4(), uuid4()
    db_session.execute(
        deals.insert(),
        [
            {"id": own, "owner_user_id": actors["sales"].id, "title": "own"},
            {"id": foreign, "owner_user_id": actors["other"].id, "title": "private"},
        ],
    )
    db_session.execute(
        related.insert(),
        [
            {"id": own, "deal_id": own, "title": "own"},
            {"id": foreign, "deal_id": foreign, "title": "private"},
            {"id": unlinked, "deal_id": None, "title": "client-only"},
        ],
    )
    db_session.flush()

    @app.get("/_scope/staff")
    def staff(actor=Depends(require_roles(Role.ADMIN, Role.MANAGER))):
        return {"id": str(actor.id)}

    # Linked documents/invoices must resolve ownership via their deal, never created_by/client_id.
    @app.get("/_scope/records")
    def records(db: Session = Depends(get_db), actor=Depends(current_user)):
        query = select(related.c.id).select_from(
            related.outerjoin(deals, related.c.deal_id == deals.c.id)
        )
        query = query.where(ownership_filter(actor, deals.c.owner_user_id))
        total = db.scalar(select(func.count()).select_from(query.subquery()))
        return {
            "total": total,
            "items": [
                str(row) for row in db.scalars(query.order_by(related.c.id).limit(1))
            ],
        }

    @app.get("/_scope/deals/{record_id}")
    def detail(
        record_id: UUID, db: Session = Depends(get_db), actor=Depends(current_user)
    ):
        row = (
            db.execute(select(deals).where(deals.c.id == record_id)).mappings().first()
        )
        if row is None:
            raise DomainError("NOT_FOUND", "Ресурс не найден", 404)
        require_record_access(actor, row["owner_user_id"])
        return {"id": str(row["id"]), "title": row["title"]}

    @app.patch("/_scope/deals/{record_id}", dependencies=[Depends(verify_csrf)])
    def edit(
        record_id: UUID, db: Session = Depends(get_db), actor=Depends(current_user)
    ):
        row = (
            db.execute(select(deals).where(deals.c.id == record_id)).mappings().first()
        )
        if row is None:
            raise DomainError("NOT_FOUND", "Ресурс не найден", 404)
        require_record_access(actor, row["owner_user_id"])
        db.execute(update(deals).where(deals.c.id == record_id).values(title="changed"))
        return {"id": str(record_id)}

    return actors, tokens, own, foreign, unlinked


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
def test_scoped_list_before_pagination(db_client, scope_data, role):
    _, tokens, own, _, _ = scope_data
    db_client.cookies.set("crm_session", tokens[role])
    response = db_client.get("/_scope/records")
    assert response.status_code == 200
    assert response.json()["total"] == (1 if role == "sales" else 3)
    assert len(response.json()["items"]) == 1
    if role == "sales":
        assert response.json()["items"] == [str(own)]
    assert db_client.get("/_scope/staff").status_code == (
        403 if role == "sales" else 200
    )


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
@pytest.mark.parametrize("method", ["get", "patch"])
def test_own_foreign_and_missing_record(
    db_client, db_session, scope_data, role, method
):
    _, tokens, own, foreign, _ = scope_data
    db_client.cookies.set("crm_session", tokens[role])
    csrf = db_client.post("/api/v1/auth/csrf").json()["csrf_token"]

    def call(path):
        return getattr(db_client, method)(path, headers={"X-CSRF-Token": csrf})

    assert call(f"/_scope/deals/{own}").status_code == 200
    response = call(f"/_scope/deals/{foreign}")
    missing = call(f"/_scope/deals/{uuid4()}")
    assert missing.status_code == 404
    if role == "sales":
        assert response.status_code == 404
        assert response.json() == missing.json()
        assert "private" not in response.text
        assert (
            db_session.scalar(select(deals.c.title).where(deals.c.id == foreign))
            == "private"
        )
    else:
        assert response.status_code == 200


@pytest.mark.parametrize(
    "state", ["anonymous", "forged", "expired", "revoked", "blocked"]
)
def test_session_rejected_on_protected_endpoints(
    db_client, db_session, scope_data, state
):
    actors, tokens, own, _, _ = scope_data
    if state != "anonymous":
        db_client.cookies.set(
            "crm_session", "forged" if state == "forged" else tokens["sales"]
        )
    session = db_session.scalar(
        select(UserSession).where(UserSession.user_id == actors["sales"].id)
    )
    if state == "expired":
        session.expires_at = now() - timedelta(seconds=1)
    if state == "revoked":
        session.revoked_at = now()
    if state == "blocked":
        actors["sales"].is_active = False
    db_session.flush()
    for path in (
        "/api/v1/auth/me",
        "/api/v1/users",
        f"/_scope/deals/{own}",
        "/_scope/records",
    ):
        assert db_client.get(path).status_code == 401
