from uuid import UUID
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.modules.auth.dependencies import current_user
from app.modules.auth.router import verify_csrf
from app.modules.deals.router import pagination
from app.modules.contracts import service
from app.modules.contracts.schemas import (
    ContractCreate,
    ContractUpdate,
    ContractResponse,
    ContractList,
)

router = APIRouter(tags=["contracts"])


@router.post(
    "/contracts",
    status_code=201,
    response_model=ContractResponse,
    dependencies=[Depends(verify_csrf)],
)
def create(
    payload: ContractCreate, db: Session = Depends(get_db), actor=Depends(current_user)
):
    return service.create_contract(db, payload, actor)


@router.get("/contracts", response_model=ContractList)
def contracts(
    client_id: UUID | None = None,
    deal_id: UUID | None = None,
    document_id: UUID | None = None,
    paging=Depends(pagination),
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.list_contracts(
        db,
        actor,
        *paging,
        client_id=client_id,
        deal_id=deal_id,
        document_id=document_id,
    )


@router.get("/clients/{client_id}/contracts", response_model=ContractList)
def client_contracts(
    client_id: UUID,
    paging=Depends(pagination),
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.list_contracts(db, actor, *paging, client_id=client_id)


@router.get("/deals/{deal_id}/contracts", response_model=ContractList)
def deal_contracts(
    deal_id: UUID,
    paging=Depends(pagination),
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.list_contracts(db, actor, *paging, deal_id=deal_id)


@router.get("/contracts/{contract_id}", response_model=ContractResponse)
def contract(
    contract_id: UUID, db: Session = Depends(get_db), actor=Depends(current_user)
):
    return service.get_contract(db, contract_id, actor)


@router.patch(
    "/contracts/{contract_id}",
    response_model=ContractResponse,
    dependencies=[Depends(verify_csrf)],
)
def update(
    contract_id: UUID,
    payload: ContractUpdate,
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.update_contract(db, contract_id, payload, actor)
