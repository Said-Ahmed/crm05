from datetime import datetime
from uuid import UUID
from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.modules.auth.dependencies import current_user
from app.modules.auth.router import verify_csrf
from app.modules.deals.router import pagination
from app.modules.contracts import link_service as service
from app.modules.contracts.schemas import ContractList
from app.modules.invoices.schemas import InvoiceList


class LinkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    contract_id: UUID
    invoice_id: UUID
    created_by: UUID
    created_at: datetime


router = APIRouter(tags=["contract-invoice-links"])


@router.post(
    "/contracts/{contract_id}/invoices/{invoice_id}",
    response_model=LinkResponse,
    dependencies=[Depends(verify_csrf)],
)
def add(
    contract_id: UUID,
    invoice_id: UUID,
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.change_link(db, contract_id, invoice_id, actor)


@router.delete(
    "/contracts/{contract_id}/invoices/{invoice_id}",
    status_code=204,
    dependencies=[Depends(verify_csrf)],
)
def remove(
    contract_id: UUID,
    invoice_id: UUID,
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    service.change_link(db, contract_id, invoice_id, actor, remove=True)
    return Response(status_code=204)


@router.get("/contracts/{contract_id}/invoices", response_model=InvoiceList)
def invoices(
    contract_id: UUID,
    paging=Depends(pagination),
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.list_invoices(db, contract_id, actor, *paging)


@router.get("/invoices/{invoice_id}/contracts", response_model=ContractList)
def contracts(
    invoice_id: UUID,
    paging=Depends(pagination),
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.list_contracts(db, invoice_id, actor, *paging)
