from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.config import Settings, get_settings
from app.core.exceptions import DomainError
from app.modules.auth.dependencies import admin_user
from app.modules.auth.router import verify_csrf
from app.modules.users import service
from app.modules.users.schemas import (
    UserCreate,
    UserPatch,
    UserResponse,
    UserList,
    RolePatch,
    StatusPatch,
)

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=UserList)
def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    sort_by: Literal["created_at", "email", "full_name"] = "created_at",
    sort_order: Literal["asc", "desc"] = "asc",
    db: Session = Depends(get_db),
    actor=Depends(admin_user),
    settings: Settings = Depends(get_settings),
):
    if page_size > settings.max_page_size:
        raise DomainError(
            "VALIDATION_ERROR", "Превышен максимальный размер страницы", 422
        )
    return service.list_users(db, page, page_size, sort_by, sort_order)


@router.post(
    "",
    response_model=UserResponse,
    status_code=201,
    dependencies=[Depends(verify_csrf)],
)
def create_user(
    payload: UserCreate, db: Session = Depends(get_db), actor=Depends(admin_user)
):
    return service.create_user(db, payload, actor.id)


@router.get("/{user_id}", response_model=UserResponse)
def get_user(user_id: UUID, db: Session = Depends(get_db), actor=Depends(admin_user)):
    return service.get_user(db, user_id)


@router.patch(
    "/{user_id}", response_model=UserResponse, dependencies=[Depends(verify_csrf)]
)
def edit_user(
    user_id: UUID,
    payload: UserPatch,
    db: Session = Depends(get_db),
    actor=Depends(admin_user),
):
    changes = payload.model_dump(exclude_unset=True)
    if any(value is None for value in changes.values()):
        raise DomainError("VALIDATION_ERROR", "Поля не могут быть null", 422)
    return service.edit_user(db, user_id, changes, actor.id)


@router.patch(
    "/{user_id}/role", response_model=UserResponse, dependencies=[Depends(verify_csrf)]
)
def change_role(
    user_id: UUID,
    payload: RolePatch,
    db: Session = Depends(get_db),
    actor=Depends(admin_user),
):
    return service.edit_user(db, user_id, {"role": payload.role.value}, actor.id)


@router.patch(
    "/{user_id}/status",
    response_model=UserResponse,
    dependencies=[Depends(verify_csrf)],
)
def change_status(
    user_id: UUID,
    payload: StatusPatch,
    db: Session = Depends(get_db),
    actor=Depends(admin_user),
):
    return service.edit_user(db, user_id, {"is_active": payload.is_active}, actor.id)
