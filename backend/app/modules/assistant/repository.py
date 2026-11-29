from sqlalchemy import select, func, delete, or_
from app.core.permissions import ownership_filter
from app.modules.deals.models import Deal
from app.modules.documents.models import Document
from app.modules.assistant.models import DocumentIndex, DocumentChunk


def documents(actor, client_id=None, deal_id=None):
    query = (
        select(Document)
        .outerjoin(Deal, Deal.id == Document.deal_id)
        .where(
            ownership_filter(actor, Deal.owner_user_id), Document.archived_at.is_(None)
        )
    )
    if client_id:
        query = query.where(
            or_(Document.client_id == client_id, Deal.client_id == client_id)
        )
    if deal_id:
        query = query.where(Document.deal_id == deal_id)
    return query


def pending(db, actor):
    query = documents(actor).where(
        ~select(DocumentIndex.document_id)
        .where(DocumentIndex.document_id == Document.id)
        .exists()
    )
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    return (
        db.scalars(query.order_by(Document.created_at, Document.id).limit(3)).all(),
        total,
    )


def coverage(db, actor, client_id=None, deal_id=None):
    ids = documents(actor, client_id, deal_id).with_only_columns(Document.id).subquery()
    return dict(
        total=db.scalar(select(func.count()).select_from(ids)),
        prepared=db.scalar(
            select(func.count())
            .select_from(DocumentIndex)
            .where(DocumentIndex.document_id.in_(select(ids.c.id)))
        ),
        incomplete=db.scalar(
            select(func.count())
            .select_from(DocumentIndex)
            .where(
                DocumentIndex.document_id.in_(select(ids.c.id)),
                DocumentIndex.status != "indexed",
            )
        ),
    )


def save_index(db, document_id, chunks, status):
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
    row = db.get(DocumentIndex, document_id)
    if row is None:
        row = DocumentIndex(
            document_id=document_id, status=status, chunk_count=len(chunks)
        )
        db.add(row)
    else:
        row.status = status
        row.chunk_count = len(chunks)
        row.indexed_at = func.now()
    db.flush()
    db.add_all(
        [
            DocumentChunk(
                document_id=document_id, position=i, locator=locator, content=text
            )
            for i, (locator, text) in enumerate(chunks)
        ]
    )


def search(db, actor, query, client_id=None, deal_id=None):
    ids = documents(actor, client_id, deal_id).with_only_columns(Document.id).subquery()
    tsquery = func.websearch_to_tsquery("russian", query)
    return db.execute(
        select(DocumentChunk, Document.title)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            DocumentChunk.document_id.in_(select(ids.c.id)),
            DocumentChunk.search_vector.op("@@")(tsquery),
        )
        .order_by(
            func.ts_rank_cd(DocumentChunk.search_vector, tsquery).desc(),
            DocumentChunk.document_id,
            DocumentChunk.position,
        )
        .limit(8)
    ).all()


def stage_id(db, code):
    from app.modules.deals.models import DealStage

    return db.scalar(select(DealStage.id).where(DealStage.code == code))


def latest_history(db, deal_id):
    from sqlalchemy.orm import joinedload
    from app.modules.deals.models import DealStageHistory

    total = db.scalar(
        select(func.count())
        .select_from(DealStageHistory)
        .where(DealStageHistory.deal_id == deal_id)
    )
    rows = db.scalars(
        select(DealStageHistory)
        .options(
            joinedload(DealStageHistory.previous_stage),
            joinedload(DealStageHistory.new_stage),
        )
        .where(DealStageHistory.deal_id == deal_id)
        .order_by(DealStageHistory.changed_at.desc(), DealStageHistory.id)
        .limit(20)
    ).all()
    return rows, total
