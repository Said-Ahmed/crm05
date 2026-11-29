from typing import Annotated
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.modules.auth.dependencies import current_user
from app.modules.dashboard import schemas, service

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
Filters = Annotated[schemas.DashboardFilters, Query()]


@router.get("/summary", response_model=schemas.Summary)
def summary(
    filters: Filters, db: Session = Depends(get_db), actor=Depends(current_user)
):
    return service.summary(db, actor, filters)


@router.get("/deals-by-stage", response_model=schemas.Stages)
def stages(
    filters: Filters, db: Session = Depends(get_db), actor=Depends(current_user)
):
    return service.stages(db, actor, filters)


@router.get("/sales-by-users", response_model=schemas.Sales)
def sales(filters: Filters, db: Session = Depends(get_db), actor=Depends(current_user)):
    return service.sales(db, actor, filters)


@router.get("/revenue", response_model=schemas.Revenue)
def revenue(
    filters: Filters, db: Session = Depends(get_db), actor=Depends(current_user)
):
    return service.revenue(db, actor, filters)


@router.get("/invoices", response_model=schemas.Invoices)
def invoices(
    filters: Filters, db: Session = Depends(get_db), actor=Depends(current_user)
):
    return service.invoices(db, actor, filters)
