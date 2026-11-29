from uuid import UUID
from typing import Literal
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import DomainError
from app.modules.auth.dependencies import current_user, require_roles
from app.modules.auth.router import verify_csrf
from app.modules.clients import service
from app.modules.clients.schemas import (
    ClientCreate,
    ClientList,
    ClientResponse,
    ClientUpdate,
)
from app.modules.clients.schemas import (
    ClientMutationResponse,
    ClientSort,
    DuplicateCheckRequest,
    DuplicateMatches,
)
from app.modules.clients.models import ClientStatus, ClientType
from app.modules.clients.schemas import ContactList
from app.modules.clients import contact_service
from app.modules.users.models import Role
from app.modules.deals.schemas import DealList
from app.modules.deals import service as deal_service

router = APIRouter(prefix="/clients", tags=["clients"])


@router.post(
    "",
    status_code=201,
    response_model=ClientMutationResponse,
    dependencies=[Depends(verify_csrf)],
)
def create_client(
    payload: ClientCreate, db: Session = Depends(get_db), actor=Depends(current_user)
):
    return service.create_client(db, payload, actor)


@router.get("", response_model=ClientList)
def list_clients(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: str | None = Query(None, max_length=320),
    client_type: ClientType | None = None,
    status: ClientStatus | None = None,
    sort_by: ClientSort = "created_at",
    sort_order: Literal["asc", "desc"] = "asc",
    db: Session = Depends(get_db),
    actor=Depends(current_user),
    settings: Settings = Depends(get_settings),
):
    if page_size > settings.max_page_size:
        raise DomainError(
            "VALIDATION_ERROR", "Превышен максимальный размер страницы", 422
        )
    return service.list_clients(
        db,
        page,
        page_size,
        actor,
        q=q,
        client_type=client_type,
        status=status,
        sort_by=sort_by,
        sort_order=sort_order,
    )


@router.post(
    "/check-duplicates",
    response_model=DuplicateMatches,
    dependencies=[Depends(verify_csrf)],
)
def check_duplicates(
    payload: DuplicateCheckRequest,
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.check_duplicates(db, payload, actor)


@router.get("/{client_id}", response_model=ClientResponse)
def get_client(
    client_id: UUID, db: Session = Depends(get_db), actor=Depends(current_user)
):
    return service.get_client(db, client_id, actor)


@router.get("/{client_id}/contacts", response_model=ContactList)
def client_contacts(
    client_id: UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    actor=Depends(current_user),
    settings: Settings = Depends(get_settings),
):
    if page_size > settings.max_page_size:
        raise DomainError(
            "VALIDATION_ERROR", "Превышен максимальный размер страницы", 422
        )
    return contact_service.list_contacts(db, page, page_size, actor, client_id)


@router.patch(
    "/{client_id}",
    response_model=ClientMutationResponse,
    dependencies=[Depends(verify_csrf)],
)
def update_client(
    client_id: UUID,
    payload: ClientUpdate,
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.update_client(db, client_id, payload, actor)


@router.post(
    "/{client_id}/archive",
    response_model=ClientResponse,
    dependencies=[Depends(verify_csrf)],
)
def archive_client(
    client_id: UUID,
    db: Session = Depends(get_db),
    actor=Depends(require_roles(Role.ADMIN, Role.MANAGER)),
):
    return service.archive_client(db, client_id, actor)


@router.get("/{client_id}/deals", response_model=DealList)
def client_deals(
    client_id: UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    actor=Depends(current_user),
    settings: Settings = Depends(get_settings),
):
    if page_size > settings.max_page_size:
        raise DomainError(
            "VALIDATION_ERROR", "Превышен максимальный размер страницы", 422
        )
    return deal_service.client_deals(db, client_id, page, page_size, actor)
