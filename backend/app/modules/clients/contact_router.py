from uuid import UUID
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import DomainError
from app.modules.auth.dependencies import current_user, require_roles
from app.modules.auth.router import verify_csrf
from app.modules.clients import contact_service as service
from app.modules.clients.schemas import (
    ContactCreate,
    ContactUpdate,
    ContactResponse,
    ContactList,
)
from app.modules.users.models import Role

router = APIRouter(prefix="/contacts", tags=["contacts"])


@router.post(
    "",
    status_code=201,
    response_model=ContactResponse,
    dependencies=[Depends(verify_csrf)],
)
def create_contact(
    payload: ContactCreate, db: Session = Depends(get_db), actor=Depends(current_user)
):
    return service.create_contact(db, payload, actor)


@router.get("", response_model=ContactList)
def list_contacts(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    client_id: UUID | None = None,
    q: str | None = Query(None, max_length=320),
    db: Session = Depends(get_db),
    actor=Depends(current_user),
    settings: Settings = Depends(get_settings),
):
    if page_size > settings.max_page_size:
        raise DomainError(
            "VALIDATION_ERROR", "Превышен максимальный размер страницы", 422
        )
    return service.list_contacts(db, page, page_size, actor, client_id, q)


@router.get("/{contact_id}", response_model=ContactResponse)
def get_contact(
    contact_id: UUID, db: Session = Depends(get_db), actor=Depends(current_user)
):
    return service.get_contact(db, contact_id, actor)


@router.patch(
    "/{contact_id}", response_model=ContactResponse, dependencies=[Depends(verify_csrf)]
)
def update_contact(
    contact_id: UUID,
    payload: ContactUpdate,
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.update_contact(db, contact_id, payload, actor)


@router.post(
    "/{contact_id}/archive",
    response_model=ContactResponse,
    dependencies=[Depends(verify_csrf)],
)
def archive_contact(
    contact_id: UUID,
    db: Session = Depends(get_db),
    actor=Depends(require_roles(Role.ADMIN, Role.MANAGER)),
):
    return service.archive_contact(db, contact_id, actor)
