from datetime import datetime, timedelta, timezone
import secrets

from sqlalchemy.orm import Session
from app.core.config import Settings
from app.core.exceptions import DomainError
from app.core.security import DUMMY_HASH, hash_password, hasher, token_hash, verify_password
from app.modules.auth import repository
from app.modules.auth.models import UserSession


def now():
    return datetime.now(timezone.utc)


def unauthorized():
    return DomainError("UNAUTHORIZED", "Требуется авторизация", 401)


def authenticate(db: Session, token: str | None):
    if not token or len(token) > 256:
        raise unauthorized()
    session = repository.session_by_hash(db, token_hash(token))
    if session is None or session.revoked_at is not None or session.expires_at <= now():
        raise unauthorized()
    user = repository.user_by_id(db, session.user_id)
    if user is None or not user.is_active:
        raise unauthorized()
    return session, user


def login(db: Session, email: str, password: str, settings: Settings, previous_token=None):
    user = repository.user_by_email(db, email)
    valid = verify_password(password, user.password_hash if user else DUMMY_HASH)
    if not valid or user is None or not user.is_active:
        raise DomainError("INVALID_CREDENTIALS", "Неверный email или пароль", 401)
    if hasher.check_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    if previous_token and len(previous_token) <= 256:
        previous = repository.session_by_hash(db, token_hash(previous_token))
        if previous:
            previous.revoked_at = now()
    user.last_login_at = now()
    token, session = new_session(db, user.id, settings)
    db.commit()
    return token, session


def new_session(db, user_id, settings):
    token = secrets.token_urlsafe(32)
    session = UserSession(user_id=user_id, session_token_hash=token_hash(token),
                          expires_at=now() + timedelta(minutes=settings.session_ttl_minutes))
    repository.add_session(db, session)
    return token, session


def refresh(db: Session, token: str, settings: Settings):
    session, user = authenticate(db, token)
    session.revoked_at = now()
    new_token, replacement = new_session(db, user.id, settings)
    db.commit()
    return new_token, replacement


def logout(db: Session, token: str):
    session, _ = authenticate(db, token)
    session.revoked_at = now()
    db.commit()
