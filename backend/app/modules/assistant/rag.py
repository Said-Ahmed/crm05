from app.core.exceptions import DomainError
from app.core.config import get_settings
from app.modules.documents import service as docs
from app.modules.documents.storage import get_storage
from app.modules.deals.service import begin_write
from app.modules.assistant import repository as repo
from app.modules.assistant.extraction import extract_bounded


def index_one(db, actor, document_id):
    document = docs.get_document(db, document_id, actor)
    if document.archived_at:
        raise DomainError("DOCUMENT_ARCHIVED", "Документ в архиве", 409)
    key, mime, expected = (
        document.storage_key,
        document.content_type,
        document.size_bytes,
    )
    settings = get_settings()
    try:
        with get_storage(settings).open(key) as stream:
            content = stream.read(settings.max_upload_size_bytes + 1)
    except (OSError, ValueError) as exc:
        raise DomainError("STORAGE_UNAVAILABLE", "Файл недоступен", 503) from exc
    if len(content) != expected or len(content) > settings.max_upload_size_bytes:
        raise DomainError(
            "STORAGE_UNAVAILABLE", "Размер файла не соответствует метаданным", 503
        )
    status, result = extract_bounded(content, mime)
    chunks, partial = result if status == "ok" else ([], False)
    state = (
        "failed"
        if status != "ok"
        else "partial" if partial else "indexed" if chunks else "empty"
    )
    begin_write(db, actor)
    document = docs.get_document(db, document_id, actor, lock=True)
    if document.archived_at:
        raise DomainError("DOCUMENT_ARCHIVED", "Документ в архиве", 409)
    if document.storage_key != key:
        raise DomainError(
            "DOCUMENT_CHANGED", "Документ изменился, повторите подготовку", 409
        )
    repo.save_index(db, document.id, chunks, state)
    db.commit()
    return dict(document_id=document_id, status=state, chunk_count=len(chunks))


def index_batch(db, actor, payload):
    if payload.document_id:
        return dict(
            items=[index_one(db, actor, payload.document_id)],
            remaining=repo.pending(db, actor)[1],
        )
    rows, _ = repo.pending(db, actor)
    ids = [row.id for row in rows]
    return dict(
        items=[index_one(db, actor, id) for id in ids],
        remaining=repo.pending(db, actor)[1],
    )
