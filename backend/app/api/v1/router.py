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

router = APIRouter(
    prefix="/api/v1",
    responses={
        status: {"model": ErrorResponse}
        for status in (400, 401, 403, 404, 409, 413, 422, 429, 500, 503)
    },
)
router.include_router(health_router)
router.include_router(auth_router)
router.include_router(users_router)
router.include_router(client_transfer_router)
router.include_router(clients_router)
router.include_router(contacts_router)

router.include_router(stages_router)

router.include_router(currency_router)

router.include_router(deals_router)

from app.modules.documents.router import router as documents_router

router.include_router(documents_router)

from app.modules.contracts.router import router as contracts_router

router.include_router(contracts_router)

from app.modules.invoices.router import router as invoices_router
from app.modules.contracts.link_router import router as links_router

router.include_router(invoices_router)
router.include_router(links_router)

from app.modules.settings.router import router as company_router

router.include_router(company_router)

from app.modules.dashboard.router import router as dashboard_router

router.include_router(dashboard_router)

from app.modules.assistant.router import router as assistant_router

router.include_router(assistant_router)
