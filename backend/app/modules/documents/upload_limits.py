"""Bound multipart input before the parser can spool an unbounded upload."""

from starlette.exceptions import HTTPException
from app.core.config import get_settings
from app.core.handlers import response

MULTIPART_OVERHEAD = 64 * 1024


class DocumentUploadLimitMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] != "http"
            or scope.get("method") != "POST"
            or scope.get("path", "").rstrip("/") != "/api/v1/documents/upload"
        ):
            return await self.app(scope, receive, send)
        limit = get_settings().max_upload_size_bytes + MULTIPART_OVERHEAD
        headers = dict(scope.get("headers", []))
        try:
            declared = int(headers.get(b"content-length", b"0"))
        except ValueError:
            declared = 0
        if declared > limit:
            return await response(
                413, "FILE_TOO_LARGE", "Превышен максимальный размер файла"
            )(scope, receive, send)
        consumed = 0

        async def bounded_receive():
            nonlocal consumed
            message = await receive()
            consumed += len(message.get("body", b""))
            if consumed > limit:
                raise HTTPException(status_code=413)
            return message

        await self.app(scope, bounded_receive, send)
