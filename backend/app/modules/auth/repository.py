from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.modules.users.models import User
from app.modules.auth.models import UserSession


def user_by_email(db: Session, email: str):
    return db.scalar(select(User).where(func.lower(User.email) == email.lower()))


def session_by_hash(db: Session, digest: str, lock=False):
    query = select(UserSession).where(UserSession.session_token_hash == digest)
    return db.scalar(query.with_for_update() if lock else query)


def add_session(db: Session, session: UserSession):
    db.add(session)
    db.flush()


def user_by_id(db: Session, user_id):
    return db.get(User, user_id)
