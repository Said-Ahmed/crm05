from datetime import datetime
from uuid import UUID
from sqlalchemy import (
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column
from app.shared.models import Base, UUIDMixin


class DocumentIndex(Base):
    __tablename__ = "assistant_document_indexes"
    __table_args__ = (
        CheckConstraint(
            "status IN ('indexed','partial','empty','failed')", name="status"
        ),
    )
    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id"), primary_key=True
    )
    status: Mapped[str] = mapped_column(String(20))
    indexed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    chunk_count: Mapped[int] = mapped_column(Integer)


class DocumentChunk(UUIDMixin, Base):
    __tablename__ = "assistant_document_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "position"),
        Index("ix_assistant_chunks_search", "search_vector", postgresql_using="gin"),
    )
    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("assistant_document_indexes.document_id"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    locator: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR, Computed("to_tsvector('russian'::regconfig, content)", persisted=True)
    )
