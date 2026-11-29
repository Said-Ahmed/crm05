from datetime import datetime, timezone
import logging
from app.core.exceptions import DomainError
from app.core.permissions import check_roles
from app.modules.deals import service as deals
from app.modules.deals import repository as deal_repo
from app.modules.documents import repository as repo
from app.modules.documents.file_validation import validate_file
from app.modules.documents.models import Document
from app.modules.documents.schemas import DocumentResponse
from app.modules.users.models import Role

logger = logging.getLogger("crm")


def snapshot(document):
    return DocumentResponse.model_validate(document).model_dump(mode="json")


def get_document(db, document_id, actor, lock=False):
    check_roles(actor, *Role)
    row = repo.get_document(db, document_id, actor, lock)
    if row is None:
        raise DomainError("NOT_FOUND", "Ресурс не найден", 404)
    return row


def validate_context(db, payload, actor):
    if payload.deal_id is not None:
        deal = deals.get_deal(db, payload.deal_id, actor, lock=True)
        deals.editable(deal)
        if payload.client_id is not None and payload.client_id != deal.client_id:
            raise DomainError(
                "DOCUMENT_CLIENT_MISMATCH",
                "Клиент документа не совпадает с клиентом сделки",
                409,
            )
        client_id = deal.client_id
    else:
        # A client ID alone does not grant sales access.
        check_roles(actor, Role.ADMIN, Role.MANAGER)
        client_id = payload.client_id
    client = deal_repo.get_client(db, client_id)
    if client is None:
        raise DomainError("NOT_FOUND", "Ресурс не найден", 404)
    if client.archived_at is not None:
        raise DomainError(
            "CLIENT_ARCHIVED", "Нельзя загрузить документ архивного клиента", 409
        )


def upload_document(db, payload, upload, actor, storage, max_size):
    deals.begin_write(db, actor)
    validate_context(db, payload, actor)
    content = upload.file.read(max_size + 1)
    if len(content) > max_size:
        raise DomainError("FILE_TOO_LARGE", "Превышен максимальный размер файла", 413)
    mime = validate_file(upload.filename, upload.content_type, content)
    key = storage.put(content)
    try:
        document = Document(
            **payload.model_dump(),
            original_filename=upload.filename,
            storage_key=key,
            content_type=mime,
            size_bytes=len(content),
            uploaded_by=actor.id,
        )
        db.add(document)
        db.flush()
        result = snapshot(document)
        repo.audit(db, actor, "document.uploaded", document, new=result)
        db.commit()
    except BaseException:
        db.rollback()
        try:
            storage.delete(key)
        except OSError:
            # Preserve the original failure, but make failed compensation visible.
            logger.error("document_cleanup_failed")
        raise
    return result


def archive_document(db, document_id, actor):
    deals.begin_write(db, actor)
    document = get_document(db, document_id, actor, lock=True)
    if document.archived_at is None:
        old = snapshot(document)
        document.archived_at = datetime.now(timezone.utc)
        db.flush()
        repo.audit(
            db, actor, "document.archived", document, old=old, new=snapshot(document)
        )
    result = snapshot(document)
    db.commit()
    return result


def list_documents(db, actor, page, page_size, client_id=None, deal_id=None, **filters):
    check_roles(actor, *Role)
    if client_id is not None:
        from app.modules.clients.service import get_client

        get_client(db, client_id, actor)
    if deal_id is not None:
        deals.get_deal(db, deal_id, actor)
    if (
        filters.get("created_from") is not None
        and filters.get("created_to") is not None
    ):
        if filters["created_from"] > filters["created_to"]:
            raise DomainError("VALIDATION_ERROR", "Начало периода больше конца", 422)
    return repo.list_documents(
        db, actor, page, page_size, client_id, deal_id, **filters
    )


def download_document(db, document_id, actor, storage):
    document = get_document(db, document_id, actor)
    try:
        stream = storage.open(document.storage_key)
    except (OSError, ValueError) as exc:
        raise DomainError(
            "STORAGE_UNAVAILABLE", "Файл временно недоступен", 503
        ) from exc
    return document, stream
