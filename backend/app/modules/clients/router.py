from uuid import UUID
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import DomainError
from app.modules.auth.dependencies import current_user, require_roles
from app.modules.auth.router import verify_csrf
from app.modules.clients import service
from app.modules.clients.schemas import ClientCreate, ClientList, ClientResponse, ClientUpdate
from app.modules.users.models import Role

router = APIRouter(prefix="/clients", tags=["clients"])


@router.post("", status_code=201, response_model=ClientResponse,
             dependencies=[Depends(verify_csrf)])
def create_client(payload: ClientCreate, db: Session = Depends(get_db), actor=Depends(current_user)):
    return service.create_client(db, payload, actor)


@router.get("", response_model=ClientList)
def list_clients(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                 db: Session = Depends(get_db), actor=Depends(current_user),
                 settings: Settings = Depends(get_settings)):
    if page_size > settings.max_page_size:
        raise DomainError("VALIDATION_ERROR", "Превышен максимальный размер страницы", 422)
    return service.list_clients(db, page, page_size, actor)


@router.get("/{client_id}", response_model=ClientResponse)
def get_client(client_id: UUID, db: Session = Depends(get_db), actor=Depends(current_user)):
    return service.get_client(db, client_id, actor)


@router.patch("/{client_id}", response_model=ClientResponse, dependencies=[Depends(verify_csrf)])
def update_client(client_id: UUID, payload: ClientUpdate,
                  db: Session = Depends(get_db), actor=Depends(current_user)):
    return service.update_client(db, client_id, payload, actor)


@router.post("/{client_id}/archive", response_model=ClientResponse,
             dependencies=[Depends(verify_csrf)])
def archive_client(client_id: UUID, db: Session = Depends(get_db),
                   actor=Depends(require_roles(Role.ADMIN, Role.MANAGER))):
    return service.archive_client(db, client_id, actor)
