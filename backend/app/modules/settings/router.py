from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.modules.auth.dependencies import current_user
from app.modules.auth.router import verify_csrf
from app.modules.settings import service
from app.modules.settings.schemas import CompanyUpdate, CompanyResponse

router = APIRouter(prefix="/settings/company", tags=["settings"])


@router.get("", response_model=CompanyResponse)
def get_company(db: Session = Depends(get_db), actor=Depends(current_user)):
    return service.get_company(db, actor)


@router.patch("", response_model=CompanyResponse, dependencies=[Depends(verify_csrf)])
def update_company(
    payload: CompanyUpdate, db: Session = Depends(get_db), actor=Depends(current_user)
):
    return service.update_company(db, payload, actor)
