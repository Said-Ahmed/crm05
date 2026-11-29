from fastapi import APIRouter
from app.api.v1.endpoints.health import router as health_router
from app.core.exceptions import ErrorResponse
from app.modules.settings.currency_router import router as currency_router
from app.modules.deals.stage_router import router as stages_router
from app.modules.deals.router import router as deals_router
from app.modules.auth.router import router as auth_router
from app.modules.users.router import router as users_router
from app.modules.clients.router import router as clients_router
from app.modules.clients.transfer_router import router as client_transfer_router
from app.modules.clients.contact_router import router as contacts_router

router = APIRouter(prefix="/api/v1", responses={
    status: {"model": ErrorResponse} for status in (400, 401, 403, 404, 409, 422, 429, 500, 503)
})
router.include_router(health_router)
router.include_router(auth_router)
router.include_router(users_router)
router.include_router(client_transfer_router)
router.include_router(clients_router)
router.include_router(contacts_router)

router.include_router(stages_router)

router.include_router(currency_router)

router.include_router(deals_router)
