from datetime import date
from typing import Annotated
from urllib.parse import quote
from uuid import UUID
from fastapi import APIRouter, Depends, Form, UploadFile, Query
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask
from sqlalchemy.orm import Session
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.modules.auth.dependencies import current_user
from app.modules.auth.router import verify_csrf
from app.modules.deals.router import pagination
from app.modules.documents import service
from app.modules.documents.schemas import (
    DocumentUpload,
    DocumentResponse,
    DocumentList,
    DocumentType,
)
from app.modules.documents.storage import get_storage


class DocumentMultipart(DocumentUpload):
    file: UploadFile


router = APIRouter(tags=["documents"])


def storage(settings: Settings = Depends(get_settings)):
    return get_storage(settings)


@router.post(
    "/documents/upload",
    status_code=201,
    response_model=DocumentResponse,
    dependencies=[Depends(verify_csrf)],
)
def upload_document(
    metadata: Annotated[DocumentMultipart, Form()],
    db: Session = Depends(get_db),
    actor=Depends(current_user),
    adapter=Depends(storage),
    settings: Settings = Depends(get_settings),
):
    payload = DocumentUpload.model_validate(metadata.model_dump(exclude={"file"}))
    return service.upload_document(
        db, payload, metadata.file, actor, adapter, settings.max_upload_size_bytes
    )


@router.get("/documents", response_model=DocumentList)
def documents(
    paging=Depends(pagination),
    q: str | None = Query(None, max_length=320),
    document_type: DocumentType | None = None,
    client_id: UUID | None = None,
    deal_id: UUID | None = None,
    created_from: date | None = None,
    created_to: date | None = None,
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.list_documents(
        db,
        actor,
        *paging,
        client_id=client_id,
        deal_id=deal_id,
        q=q,
        document_type=document_type,
        created_from=created_from,
        created_to=created_to,
    )


@router.get("/clients/{client_id}/documents", response_model=DocumentList)
def client_documents(
    client_id: UUID,
    paging=Depends(pagination),
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.list_documents(db, actor, *paging, client_id=client_id)


@router.get("/deals/{deal_id}/documents", response_model=DocumentList)
def deal_documents(
    deal_id: UUID,
    paging=Depends(pagination),
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.list_documents(db, actor, *paging, deal_id=deal_id)


@router.get("/documents/{document_id}", response_model=DocumentResponse)
def document(
    document_id: UUID, db: Session = Depends(get_db), actor=Depends(current_user)
):
    return service.get_document(db, document_id, actor)


@router.get("/documents/{document_id}/download")
def download(
    document_id: UUID,
    db: Session = Depends(get_db),
    actor=Depends(current_user),
    adapter=Depends(storage),
):
    document, stream = service.download_document(db, document_id, actor, adapter)

    def chunks():
        try:
            while chunk := stream.read(64 * 1024):
                yield chunk
        finally:
            stream.close()

    return StreamingResponse(
        chunks(),
        media_type=document.content_type,
        background=BackgroundTask(stream.close),
        headers={
            "Content-Disposition": "attachment; filename*=UTF-8''"
            + quote(document.original_filename, safe=""),
            "Content-Length": str(document.size_bytes),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post(
    "/documents/{document_id}/archive",
    response_model=DocumentResponse,
    dependencies=[Depends(verify_csrf)],
)
def archive(
    document_id: UUID, db: Session = Depends(get_db), actor=Depends(current_user)
):
    return service.archive_document(db, document_id, actor)
