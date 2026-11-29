from sqlalchemy import func, select, text, update
from app.modules.users.models import User
from app.modules.auth.models import UserSession
from app.modules.audit.models import AuditLog


def serialize_user_writes(db):
    # Serialize last-admin checks and CLI bootstrap, including concurrent requests.
    db.execute(text("SELECT pg_advisory_xact_lock(43048)"))


def get_user(db, user_id):
    return db.get(User, user_id)


def list_users(db, page, page_size, sort_by, sort_order):
    column = getattr(User, sort_by)
    order = column.desc() if sort_order == "desc" else column.asc()
    items = db.scalars(
        select(User)
        .order_by(order, User.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return items, db.scalar(select(func.count()).select_from(User))


def active_admin_count(db):
    return db.scalar(
        select(func.count())
        .select_from(User)
        .where(User.role == "admin", User.is_active)
    )


def admin_exists(db):
    return db.scalar(select(User.id).where(User.role == "admin").limit(1)) is not None


def revoke_sessions(db, user_id, timestamp):
    db.execute(
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=timestamp)
    )


def add_user(db, user):
    db.add(user)
    db.flush()


def audit(db, actor_id, action, user_id, old=None, new=None):
    db.add(
        AuditLog(
            user_id=actor_id,
            action=action,
            entity_type="user",
            entity_id=user_id,
            old_values=old,
            new_values=new,
        )
    )
