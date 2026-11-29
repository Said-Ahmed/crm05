import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.core.exceptions import DomainError

logger = logging.getLogger("crm")


def response(status, code, message, details=None, headers=None):
    return JSONResponse(
        status_code=status,
        headers=headers,
        content={"error": {"code": code, "message": message, "details": details or []}},
    )


def register_handlers(app: FastAPI):
    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError):
        return response(exc.status_code, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Do not echo input values or validator contexts containing secrets.
        details = [
            {"field": ".".join(map(str, e["loc"])), "message": "Некорректное значение"}
            for e in exc.errors()
        ]
        return response(422, "VALIDATION_ERROR", "Проверьте переданные данные", details)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        codes = {
            401: "UNAUTHORIZED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            405: "METHOD_NOT_ALLOWED",
            409: "CONFLICT",
            413: "FILE_TOO_LARGE",
        }
        messages = {
            401: "Требуется авторизация",
            403: "Нет прав",
            404: "Ресурс не найден",
            405: "Метод не поддерживается",
            409: "Конфликт состояния",
            413: "Превышен максимальный размер файла",
        }
        return response(
            exc.status_code,
            codes.get(exc.status_code, "HTTP_ERROR"),
            messages.get(exc.status_code, "Ошибка запроса"),
            headers=exc.headers,
        )

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception):
        logger.error("unhandled_error", extra={"exception_type": type(exc).__name__})
        return response(500, "INTERNAL_ERROR", "Внутренняя ошибка сервера")
