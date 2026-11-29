from datetime import timedelta
from uuid import UUID, uuid4
import pytest
from sqlalchemy import func, select, delete, text
from sqlalchemy.exc import IntegrityError
from app.core.security import token_hash
from app.core.exceptions import DomainError
from app.modules.audit.models import AuditLog
from app.modules.auth.models import UserSession
from app.modules.auth.service import now
from app.modules.deals.models import DealStage
from app.modules.deals import stage_service as service
from app.modules.deals.stage_schemas import StageCreate, StageReorder
from app.modules.users.models import User

BASE = "/api/v1/deal-stages"


@pytest.fixture
def stage_context(db_session, db_client):
    actors = {}
    tokens = {}
    for role in ("admin", "manager", "sales"):
        actor = User(
            email=f"{role}-stages@example.com",
            full_name=role,
            role=role,
            password_hash="unused-in-session-tests",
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
        actors[role], tokens[role] = actor, token
    db_session.commit()
    db_client.cookies.set("crm_session", tokens["admin"])
    return actors, tokens


def csrf(client):
    return {"X-CSRF-Token": client.post("/api/v1/auth/csrf").json()["csrf_token"]}


def all_rows(db):
    return list(db.scalars(select(DealStage).order_by(DealStage.position)))


def create(client, code="qualification", name="Квалификация"):
    return client.post(BASE, headers=csrf(client), json={"code": code, "name": name})


def test_initial_seed_and_idempotence(db_session):
    rows = all_rows(db_session)
    assert [(r.code, r.name) for r in rows] == list(service.INITIAL_STAGES)
    assert [r.position for r in rows] == [1, 2, 3, 4, 5]
    assert all(r.is_system and r.is_active for r in rows)
    assert [r.code for r in rows if r.is_won] == ["won"]
    assert [r.code for r in rows if r.is_lost] == ["lost"]
    original = [service.snapshot(r) for r in rows]
    assert service.seed_initial_stages(db_session) == 0
    assert [service.snapshot(r) for r in all_rows(db_session)] == original
    assert db_session.scalar(select(func.count()).select_from(AuditLog)) == 0


def test_seed_empty_and_partial_catalog(db_session):
    db_session.execute(delete(DealStage))
    db_session.commit()
    assert service.seed_initial_stages(db_session) == 5
    assert service.seed_initial_stages(db_session) == 0
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(AuditLog.action == "deal_stage.seeded")
        )
        == 5
    )
    db_session.execute(delete(DealStage).where(DealStage.code == "new"))
    db_session.commit()
    with pytest.raises(DomainError, match="частично"):
        service.seed_initial_stages(db_session)
    assert len(all_rows(db_session)) == 4


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
def test_read_active_pagination_and_admin_inactive(
    db_client, db_session, stage_context, role
):
    actors, tokens = stage_context
    new = all_rows(db_session)[0]
    service.set_active(db_session, actors["admin"], new.id, False)
    db_client.cookies.set("crm_session", tokens[role])
    response = db_client.get(BASE + "?page_size=2")
    assert response.status_code == 200
    assert response.json()["total"] == 4
    assert len(response.json()["items"]) == 2
    assert all(item["is_active"] for item in response.json()["items"])
    assert db_client.get(BASE + "?page=99").json()["items"] == []
    response = db_client.get(BASE + "?include_inactive=true")
    assert response.status_code == (200 if role == "admin" else 403)
    if role == "admin":
        assert response.json()["total"] == 5


def test_admin_stage_lifecycle_and_audit(db_client, db_session, stage_context):
    response = create(db_client)
    assert response.status_code == 201, response.text
    row = response.json()
    assert UUID(row["id"]) and row["position"] == 4
    assert not row["is_system"] and not row["is_won"] and not row["is_lost"]
    stages = db_client.get(BASE).json()["items"]
    assert [s["code"] for s in stages] == [
        "new",
        "negotiation",
        "commercial_offer",
        "qualification",
        "won",
        "lost",
    ]
    assert [s["position"] for s in stages] == list(range(1, 7))
    assert (
        db_client.patch(
            f"{BASE}/{row['id']}",
            headers=csrf(db_client),
            json={"name": "  Проверка  "},
        ).json()["name"]
        == "Проверка"
    )
    assert (
        db_client.post(
            f"{BASE}/{row['id']}/deactivate", headers=csrf(db_client)
        ).json()["is_active"]
        is False
    )
    assert (
        db_client.post(f"{BASE}/{row['id']}/activate", headers=csrf(db_client)).json()[
            "is_active"
        ]
        is True
    )
    actions = list(db_session.scalars(select(AuditLog.action)))
    assert "deal_stage.created" in actions and "deal_stage.updated" in actions
    assert "deal_stage.activated" in actions and "deal_stage.deactivated" in actions
    assert actions.count("deal_stage.reordered") == 2


def test_reorder_including_inactive_and_noop(db_client, db_session, stage_context):
    custom = create(db_client).json()
    db_client.post(f"{BASE}/{custom['id']}/deactivate", headers=csrf(db_client))
    rows = all_rows(db_session)
    normals = [r for r in rows if not r.is_won and not r.is_lost]
    order = [str(r.id) for r in reversed(normals)]
    response = db_client.patch(
        BASE + "/reorder", headers=csrf(db_client), json={"stage_ids": order}
    )
    assert response.status_code == 200, response.text
    assert [r["id"] for r in response.json()[:-2]] == order
    assert [r["code"] for r in response.json()[-2:]] == ["won", "lost"]
    count = db_session.scalar(select(func.count()).select_from(AuditLog))
    assert (
        db_client.patch(
            BASE + "/reorder", headers=csrf(db_client), json={"stage_ids": order}
        ).status_code
        == 200
    )
    assert db_session.scalar(select(func.count()).select_from(AuditLog)) == count
    assert service.seed_initial_stages(db_session) == 0
    assert [str(r.id) for r in all_rows(db_session)[:-2]] == order


@pytest.mark.parametrize(
    "field,value",
    [
        ("code", "changed"),
        ("position", 1),
        ("is_won", False),
        ("is_lost", True),
        ("is_system", False),
        ("is_active", False),
    ],
)
def test_terminal_flags_and_immutable_fields_cannot_be_patched(
    db_client, db_session, stage_context, field, value
):
    won = next(r for r in all_rows(db_session) if r.code == "won")
    response = db_client.patch(
        f"{BASE}/{won.id}",
        headers=csrf(db_client),
        json={"name": "Подмена", field: value},
    )
    assert response.status_code == 422
    assert (
        db_client.delete(f"{BASE}/{won.id}", headers=csrf(db_client)).status_code == 405
    )
    db_session.refresh(won)
    assert won.name == "Успешно закрыта" and won.is_won and won.is_system


def test_terminal_names_and_state_preserve_type(db_client, db_session, stage_context):
    won = next(r for r in all_rows(db_session) if r.is_won)
    response = db_client.patch(
        f"{BASE}/{won.id}", headers=csrf(db_client), json={"name": "Выиграна"}
    )
    assert response.status_code == 200 and response.json()["is_won"]
    inactive = db_client.post(f"{BASE}/{won.id}/deactivate", headers=csrf(db_client))
    assert (
        inactive.status_code == 200
        and not inactive.json()["is_active"]
        and inactive.json()["is_won"]
    )
    assert db_client.post(f"{BASE}/{won.id}/activate", headers=csrf(db_client)).json()[
        "is_won"
    ]


@pytest.mark.parametrize("role", ["manager", "sales"])
@pytest.mark.parametrize(
    "action", ["create", "rename", "reorder", "activate", "deactivate"]
)
def test_admin_only_writes(db_client, db_session, stage_context, role, action):
    _, tokens = stage_context
    db_client.cookies.set("crm_session", tokens[role])
    stage = all_rows(db_session)[0]
    headers = csrf(db_client)
    if action == "create":
        response = db_client.post(
            BASE, headers=headers, json={"code": "extra", "name": "Extra"}
        )
    elif action == "rename":
        response = db_client.patch(
            f"{BASE}/{stage.id}", headers=headers, json={"name": "Extra"}
        )
    elif action == "reorder":
        response = db_client.patch(
            BASE + "/reorder", headers=headers, json={"stage_ids": []}
        )
    else:
        response = db_client.post(f"{BASE}/{stage.id}/{action}", headers=headers)
    assert response.status_code == 403
    assert len(all_rows(db_session)) == 5
    assert db_session.scalar(select(func.count()).select_from(AuditLog)) == 0


@pytest.mark.parametrize(
    "payload",
    [
        {"code": "X", "name": "Имя"},
        {"code": "ok", "name": " "},
        {"code": "ok", "name": "x" * 121},
        {"code": "x" * 51, "name": "Имя"},
        {"code": "ok", "name": "Имя", "is_won": True},
    ],
)
def test_create_validation(db_client, stage_context, payload):
    assert (
        db_client.post(BASE, headers=csrf(db_client), json=payload).status_code == 422
    )


def test_conflicts_missing_and_page_size(db_client, db_session, stage_context, app):
    assert create(db_client, "won").json()["error"]["code"] == "STAGE_CODE_RESERVED"
    assert create(db_client).status_code == 201
    assert create(db_client).json()["error"]["code"] == "STAGE_CODE_EXISTS"
    assert (
        db_client.patch(
            f"{BASE}/{uuid4()}", headers=csrf(db_client), json={"name": "X"}
        ).status_code
        == 404
    )
    assert (
        db_client.post(
            f"{BASE}/{uuid4()}/activate", headers=csrf(db_client)
        ).status_code
        == 404
    )
    for query in ("page=0", "page_size=0", "page_size=101", "include_inactive=wrong"):
        assert db_client.get(BASE + "?" + query).status_code == 422
    from app.core.config import get_settings

    app.dependency_overrides[get_settings] = lambda: get_settings().model_copy(
        update={"max_page_size": 1}
    )
    assert db_client.get(BASE + "?page_size=2").status_code == 422


def test_reorder_rejects_stale_incomplete_or_terminal_lists(
    db_client, db_session, stage_context
):
    rows = all_rows(db_session)
    normals = [str(r.id) for r in rows[:-2]]
    for order, status in [
        (normals[:-1], 409),
        (normals + [str(rows[-1].id)], 409),
        ([str(uuid4())], 409),
        (normals + normals[:1], 422),
    ]:
        response = db_client.patch(
            BASE + "/reorder", headers=csrf(db_client), json={"stage_ids": order}
        )
        assert response.status_code == status
    assert [r.position for r in all_rows(db_session)] == [1, 2, 3, 4, 5]


def test_auth_csrf_and_revocation(db_client, db_session, stage_context):
    _, tokens = stage_context
    db_client.cookies.clear()
    assert db_client.get(BASE).status_code == 401
    assert create(db_client).status_code == 401
    db_client.cookies.set("crm_session", tokens["admin"])
    assert db_client.post(BASE, json={"code": "x", "name": "Имя"}).status_code == 403
    session = db_session.scalar(
        select(UserSession).where(
            UserSession.session_token_hash == token_hash(tokens["admin"])
        )
    )
    session.revoked_at = now()
    db_session.commit()
    assert db_client.get(BASE).status_code == 401


@pytest.mark.parametrize("operation", ["create", "rename", "reorder", "deactivate"])
def test_audit_and_stage_changes_rollback_together(
    db_client, db_session, stage_context, app, monkeypatch, operation
):
    from sqlalchemy.orm import Session
    from app.core.database import get_db

    rows = all_rows(db_session)
    old = [service.snapshot(row) for row in rows]

    def broken_audit(*args, **kwargs):
        raise RuntimeError("audit failure")

    monkeypatch.setattr(service.repo, "audit", broken_audit)
    with Session(
        bind=db_session.connection(), join_transaction_mode="create_savepoint"
    ) as isolated:
        app.dependency_overrides[get_db] = lambda: isolated
        if operation == "create":
            response = create(db_client)
        elif operation == "rename":
            response = db_client.patch(
                f"{BASE}/{rows[0].id}",
                headers=csrf(db_client),
                json={"name": "Изменено"},
            )
        elif operation == "reorder":
            response = db_client.patch(
                BASE + "/reorder",
                headers=csrf(db_client),
                json={"stage_ids": [str(r.id) for r in reversed(rows[:-2])]},
            )
        else:
            response = db_client.post(
                f"{BASE}/{rows[0].id}/deactivate", headers=csrf(db_client)
            )
        assert response.status_code == 500
    db_session.expire_all()
    assert [service.snapshot(row) for row in all_rows(db_session)] == old
    assert db_session.scalar(select(func.count()).select_from(AuditLog)) == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"position": 0},
        {"position": 1},
        {"code": "new"},
        {"name": " "},
        {"is_won": True},
        {"is_system": True},
        {"code": "UPPER"},
    ],
)
def test_database_constraints(db_session, changes):
    row = {"code": "extra", "name": "Extra", "position": 6, **changes}
    with db_session.begin_nested():
        db_session.add(DealStage(**row))
        with pytest.raises(IntegrityError):
            db_session.flush()
        db_session.rollback()


def test_deactivation_and_rename_noop(db_client, db_session, stage_context):
    row = all_rows(db_session)[0]
    assert (
        db_client.post(f"{BASE}/{row.id}/activate", headers=csrf(db_client)).status_code
        == 200
    )
    assert (
        db_client.patch(
            f"{BASE}/{row.id}", headers=csrf(db_client), json={"name": row.name}
        ).status_code
        == 200
    )
    assert db_session.scalar(select(func.count()).select_from(AuditLog)) == 0


def test_seed_preserves_custom_names_and_inactive_system_stage(
    db_client, db_session, stage_context
):
    row = all_rows(db_session)[0]
    assert (
        db_client.patch(
            f"{BASE}/{row.id}", headers=csrf(db_client), json={"name": "Моё название"}
        ).status_code
        == 200
    )
    assert (
        db_client.post(
            f"{BASE}/{row.id}/deactivate", headers=csrf(db_client)
        ).status_code
        == 200
    )
    old = [service.snapshot(r) for r in all_rows(db_session)]
    assert service.seed_initial_stages(db_session) == 0
    assert [service.snapshot(r) for r in all_rows(db_session)] == old


def test_service_rechecks_role_after_lock(db_session, stage_context):
    actors, _ = stage_context
    actor = actors["admin"]
    # Simulate a stale principal whose stored role has changed since auth.
    db_session.execute(
        text("UPDATE users SET role='sales' WHERE id=:id"), {"id": actor.id}
    )
    assert actor.role == "admin"
    with pytest.raises(DomainError) as caught:
        service.create_stage(
            db_session, actor, StageCreate(code="blocked", name="Blocked")
        )
    assert caught.value.status_code == 403
    assert len(all_rows(db_session)) == 5
