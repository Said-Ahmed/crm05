from typing import Literal
from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import DomainError
from app.core.exceptions import ErrorResponse
from app.modules.auth.dependencies import current_user, require_roles
from app.modules.auth.router import verify_csrf
from app.modules.clients.models import ClientType, ClientStatus
from app.modules.clients.schemas import ClientSort, ImportReport
from app.modules.clients import transfer_service as service
from app.modules.users.models import Role

router = APIRouter(prefix="/clients", tags=["clients"])


@router.post(
    "/import",
    response_model=ImportReport,
    dependencies=[Depends(verify_csrf)],
    responses={413: {"model": ErrorResponse}},
)
async def import_clients(
    file: UploadFile = File(...),
    dry_run: bool = True,
    allow_duplicates: bool = False,
    db: Session = Depends(get_db),
    actor=Depends(require_roles(Role.ADMIN, Role.MANAGER)),
    settings: Settings = Depends(get_settings),
):
    try:
        data = await file.read(settings.max_upload_size_bytes + 1)
        if len(data) > settings.max_upload_size_bytes:
            raise DomainError("UPLOAD_TOO_LARGE", "Превышен размер файла", 413)
        # Parsing and sync database work run outside the event loop.
        from starlette.concurrency import run_in_threadpool

        return await run_in_threadpool(
            service.import_clients,
            db,
            actor,
            data,
            file.filename,
            file.content_type,
            settings,
            dry_run,
            allow_duplicates,
        )
    finally:
        await file.close()


@router.get(
    "/export",
    response_class=Response,
    responses={
        200: {
            "content": {
                "text/csv": {"schema": {"type": "string", "format": "binary"}},
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {
                    "schema": {"type": "string", "format": "binary"}
                },
            }
        }
    },
)
def export_clients(
    format: Literal["csv", "xlsx"] = "csv",
    q: str | None = Query(None, max_length=320),
    client_type: ClientType | None = None,
    status: ClientStatus | None = None,
    sort_by: ClientSort = "created_at",
    sort_order: Literal["asc", "desc"] = "asc",
    db: Session = Depends(get_db),
    actor=Depends(current_user),
    settings: Settings = Depends(get_settings),
):
    data, media_type = service.export_clients(
        db,
        actor,
        settings,
        format,
        q=q,
        client_type=client_type,
        status=status,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    return Response(
        data,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="clients.{format}"',
            "Cache-Control": "no-store",
        },
    )
