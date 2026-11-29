from uuid import UUID
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import DomainError
from app.modules.auth.dependencies import admin_user, current_user
from app.modules.auth.router import verify_csrf
from app.modules.deals import stage_service as service
from app.modules.deals.stage_schemas import (
    StageCreate,
    StageList,
    StageReorder,
    StageResponse,
    StageUpdate,
)

router = APIRouter(prefix="/deal-stages", tags=["deal-stages"])


@router.get("", response_model=StageList)
def list_stages(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    include_inactive: bool = False,
    db: Session = Depends(get_db),
    actor=Depends(current_user),
    settings: Settings = Depends(get_settings),
):
    if page_size > settings.max_page_size:
        raise DomainError(
            "VALIDATION_ERROR", "Превышен максимальный размер страницы", 422
        )
    return service.list_stages(db, actor, page, page_size, include_inactive)


@router.post(
    "",
    response_model=StageResponse,
    status_code=201,
    dependencies=[Depends(verify_csrf)],
)
def create_stage(
    payload: StageCreate, db: Session = Depends(get_db), actor=Depends(admin_user)
):
    return service.create_stage(db, actor, payload)


@router.patch(
    "/reorder", response_model=list[StageResponse], dependencies=[Depends(verify_csrf)]
)
def reorder_stages(
    payload: StageReorder, db: Session = Depends(get_db), actor=Depends(admin_user)
):
    return service.reorder_stages(db, actor, payload)


@router.patch(
    "/{stage_id}", response_model=StageResponse, dependencies=[Depends(verify_csrf)]
)
def rename_stage(
    stage_id: UUID,
    payload: StageUpdate,
    db: Session = Depends(get_db),
    actor=Depends(admin_user),
):
    return service.rename_stage(db, actor, stage_id, payload)


@router.post(
    "/{stage_id}/activate",
    response_model=StageResponse,
    dependencies=[Depends(verify_csrf)],
)
def activate_stage(
    stage_id: UUID, db: Session = Depends(get_db), actor=Depends(admin_user)
):
    return service.set_active(db, actor, stage_id, True)


@router.post(
    "/{stage_id}/deactivate",
    response_model=StageResponse,
    dependencies=[Depends(verify_csrf)],
)
def deactivate_stage(
    stage_id: UUID, db: Session = Depends(get_db), actor=Depends(admin_user)
):
    return service.set_active(db, actor, stage_id, False)
