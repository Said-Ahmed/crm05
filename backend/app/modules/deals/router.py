from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import DomainError
from app.modules.auth.dependencies import current_user
from app.modules.auth.router import verify_csrf
from app.modules.deals import service
from app.modules.deals.schemas import (
    DealCreate,
    DealUpdate,
    DealView,
    DealList,
    DealSort,
    HistoryList,
    DealStageChange,
    DealOptions,
    OwnerOptions,
)
from app.modules.deals.validation import MAX_AMOUNT
from app.shared.currencies import CurrencyCode

router = APIRouter(prefix="/deals", tags=["deals"])
MoneyFilter = Annotated[
    Decimal | None, Query(ge=0, le=MAX_AMOUNT, max_digits=15, decimal_places=2)
]


def pagination(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    settings: Settings = Depends(get_settings),
):
    if page_size > settings.max_page_size:
        raise DomainError(
            "VALIDATION_ERROR", "Превышен максимальный размер страницы", 422
        )
    return page, page_size


@router.post(
    "", status_code=201, response_model=DealView, dependencies=[Depends(verify_csrf)]
)
def create_deal(
    payload: DealCreate, db: Session = Depends(get_db), actor=Depends(current_user)
):
    return service.create_deal(db, payload, actor)


@router.get("", response_model=DealList)
def list_deals(
    paging=Depends(pagination),
    q: str | None = Query(None, max_length=320),
    client_id: UUID | None = None,
    owner_user_id: UUID | None = None,
    stage_id: UUID | None = None,
    currency: CurrencyCode | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    amount_min: MoneyFilter = None,
    amount_max: MoneyFilter = None,
    sort_by: DealSort = "created_at",
    sort_order: Literal["asc", "desc"] = "desc",
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.list_deals(
        db,
        *paging,
        actor,
        q=q,
        client_id=client_id,
        owner_user_id=owner_user_id,
        stage_id=stage_id,
        currency=currency,
        date_from=date_from,
        date_to=date_to,
        amount_min=amount_min,
        amount_max=amount_max,
        sort_by=sort_by,
        sort_order=sort_order,
    )


@router.get("/options", response_model=DealOptions)
def deal_options(db: Session = Depends(get_db), actor=Depends(current_user)):
    return service.deal_options(db, actor)


@router.get("/options/owners", response_model=OwnerOptions)
def owner_options(
    paging=Depends(pagination),
    q: str | None = Query(None, max_length=200),
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.owner_options(db, *paging, actor, q)


@router.get("/{deal_id}", response_model=DealView)
def get_deal(deal_id: UUID, db: Session = Depends(get_db), actor=Depends(current_user)):
    return service.get_deal(db, deal_id, actor)


@router.patch(
    "/{deal_id}", response_model=DealView, dependencies=[Depends(verify_csrf)]
)
def update_deal(
    deal_id: UUID,
    payload: DealUpdate,
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.update_deal(db, deal_id, payload, actor)


@router.get("/{deal_id}/stage-history", response_model=HistoryList)
def stage_history(
    deal_id: UUID,
    paging=Depends(pagination),
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.list_history(db, deal_id, *paging, actor)


@router.patch(
    "/{deal_id}/stage", response_model=DealView, dependencies=[Depends(verify_csrf)]
)
def change_stage(
    deal_id: UUID,
    payload: DealStageChange,
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.change_stage(db, deal_id, payload, actor)


@router.post(
    "/{deal_id}/archive", response_model=DealView, dependencies=[Depends(verify_csrf)]
)
def archive_deal(
    deal_id: UUID, db: Session = Depends(get_db), actor=Depends(current_user)
):
    return service.archive_deal(db, deal_id, actor)
