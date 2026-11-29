from sqlalchemy.exc import IntegrityError
from app.core.exceptions import DomainError
from app.core.security import hash_password
from app.modules.auth.service import now
from app.modules.users.models import User
from app.modules.users import repository as repo
from app.core.permissions import check_roles
from app.modules.users.models import Role


def missing():
    return DomainError("NOT_FOUND", "Пользователь не найден", 404)


def get_user(db, user_id):
    user = repo.get_user(db, user_id)
    if user is None:
        raise missing()
    return user


def list_users(db, page, page_size, sort_by, sort_order):
    items, total = repo.list_users(db, page, page_size, sort_by, sort_order)
    return dict(items=items, total=total, page=page, page_size=page_size)


def commit(db):
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise DomainError("EMAIL_EXISTS", "Email уже используется", 409) from exc
        raise


def create_user(db, payload, actor_id=None, bootstrap=False):
    repo.serialize_user_writes(db)
    if not bootstrap:
        check_actor(db, actor_id)
    if bootstrap and repo.admin_exists(db):
        raise DomainError("ADMIN_EXISTS", "Первый администратор уже создан", 409)
    if bootstrap and payload.role.value != "admin":
        raise DomainError(
            "VALIDATION_ERROR", "Первый пользователь должен быть администратором", 422
        )
    user = User(
        email=str(payload.email).lower(),
        full_name=payload.full_name,
        role=payload.role.value,
        password_hash=hash_password(payload.password.get_secret_value()),
    )
    try:
        repo.add_user(db, user)
    except IntegrityError as exc:
        db.rollback()
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise DomainError("EMAIL_EXISTS", "Email уже используется", 409) from exc
        raise
    repo.audit(
        db,
        actor_id,
        "user.created",
        user.id,
        new={"role": user.role, "is_active": True},
    )
    commit(db)
    return user


def edit_user(db, user_id, changes, actor_id):
    repo.serialize_user_writes(db)
    check_actor(db, actor_id)
    user = get_user(db, user_id)
    was_admin = user.role == "admin" and user.is_active
    if was_admin and (
        changes.get("role", user.role) != "admin"
        or not changes.get("is_active", user.is_active)
    ):
        if repo.active_admin_count(db) <= 1:
            raise DomainError(
                "LAST_ADMIN",
                "Нельзя отключить последнего активного администратора",
                409,
            )
    old = {key: getattr(user, key) for key in changes}
    for key, value in changes.items():
        setattr(user, key, str(value).lower() if key == "email" else value)
    if any(
        key in changes and old[key] != changes[key] for key in ("role", "is_active")
    ):
        repo.revoke_sessions(db, user.id, now())
    repo.audit(db, actor_id, "user.updated", user.id, old, changes)
    commit(db)
    return user


def check_actor(db, actor_id):
    actor = repo.get_user(db, actor_id)
    if actor:
        db.refresh(actor)
    if actor is None:
        raise DomainError("FORBIDDEN", "Нет прав", 403)
    check_roles(actor, Role.ADMIN)
