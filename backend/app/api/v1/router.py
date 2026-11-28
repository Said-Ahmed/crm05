from fastapi import APIRouter
from app.api.v1.endpoints.health import router as health_router
from app.core.exceptions import ErrorResponse

router = APIRouter(prefix="/api/v1", responses={
    status: {"model": ErrorResponse} for status in (400, 401, 403, 404, 409, 422, 500, 503)
})
router.include_router(health_router)
