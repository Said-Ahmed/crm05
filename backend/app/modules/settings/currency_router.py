from fastapi import APIRouter, Depends, Query
from app.core.config import Settings, get_settings
from app.core.exceptions import DomainError
from app.modules.auth.dependencies import current_user
from app.modules.settings.currency_schemas import CurrencyList
from app.modules.settings.currency_service import list_currencies

router = APIRouter(tags=["currencies"])


@router.get("/currencies", response_model=CurrencyList)
def currencies(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    actor=Depends(current_user),
    settings: Settings = Depends(get_settings),
):
    if page_size > settings.max_page_size:
        raise DomainError(
            "VALIDATION_ERROR", "Превышен максимальный размер страницы", 422
        )
    return list_currencies(actor, page, page_size)
