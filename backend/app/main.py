from fastapi import FastAPI
from app.core.config import get_settings
from app.api.v1.router import router
from app.core.handlers import register_handlers
from app.core.logging import configure_logging, RequestLogMiddleware


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()
    application = FastAPI(
        title="CRM API", version="0.1.0", debug=False,
        description="REST API внутренней CRM отдела продаж",
        openapi_tags=[{"name": "health", "description": "Проверка доступности API и PostgreSQL"}],
    )
    register_handlers(application)
    application.add_middleware(RequestLogMiddleware)
    application.include_router(router)
    application.state.settings = settings
    return application


app = create_app()
