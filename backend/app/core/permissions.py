"""Role and ownership policies. Owner IDs must be resolved by the server."""

from typing import Protocol
from uuid import UUID

from sqlalchemy import true
from sqlalchemy.sql.elements import ColumnElement

from app.core.exceptions import DomainError
from app.modules.users.models import Role


class Principal(Protocol):
    id: UUID
    role: str
    is_active: bool


def check_roles(user: Principal, *roles: Role) -> None:
    if not user.is_active or not isinstance(user.id, UUID):
        raise DomainError("UNAUTHORIZED", "Требуется авторизация", 401)
    if user.role not in roles or user.role not in tuple(Role):
        raise DomainError("FORBIDDEN", "Нет прав", 403)


def ownership_filter(user: Principal, owner_column) -> ColumnElement:
    """Apply in SQL before count, sorting and pagination, also for related records."""
    check_roles(user, *Role)
    if user.role in (Role.ADMIN, Role.MANAGER):
        return true()
    return owner_column == user.id


def require_record_access(user: Principal, owner_user_id: UUID | None) -> None:
    """For deals or records linked to a deal; no deal means no sales access."""
    check_roles(user, *Role)
    if user.role in (Role.ADMIN, Role.MANAGER):
        return
    if owner_user_id is None or owner_user_id != user.id:
        # Do not disclose whether a foreign resource exists.
        raise DomainError("NOT_FOUND", "Ресурс не найден", 404)
