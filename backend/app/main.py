from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import get_settings
from app.api.v1.router import router
from app.core.handlers import register_handlers
from app.core.logging import configure_logging, RequestLogMiddleware


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()
    application = FastAPI(
        title="CRM API",
        version="0.1.0",
        debug=False,
        description="REST API внутренней CRM отдела продаж",
        openapi_tags=[
            {"name": "health", "description": "Проверка доступности API и PostgreSQL"},
            {"name": "auth", "description": "Вход, обновление и отзыв cookie-сессий"},
            {"name": "users", "description": "Управление пользователями (admin)"},
            {"name": "clients", "description": "Общий каталог клиентов"},
            {"name": "contacts", "description": "Контактные лица клиентов"},
            {"name": "deal-stages", "description": "Этапы сделок и настройки воронки"},
            {"name": "deals", "description": "Сделки и история этапов"},
            {"name": "currencies", "description": "Поддерживаемые валюты"},
        ],
    )
    register_handlers(application)
    from app.modules.documents.upload_limits import DocumentUploadLimitMiddleware

    application.add_middleware(DocumentUploadLimitMiddleware)
    application.add_middleware(RequestLogMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
    )
    application.include_router(router)
    application.state.settings = settings
    return application


app = create_app()
