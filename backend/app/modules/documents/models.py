from datetime import datetime
from uuid import UUID
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column
from app.shared.models import Base, UUIDMixin, ArchiveMixin


class Document(UUIDMixin, ArchiveMixin, Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            "document_type IN ('contract', 'invoice', 'commercial_offer')",
            name="document_type",
        ),
        CheckConstraint("length(trim(title)) > 0", name="title_not_blank"),
        CheckConstraint("size_bytes >= 0", name="size_nonnegative"),
        CheckConstraint(
            "client_id IS NOT NULL OR deal_id IS NOT NULL", name="context_required"
        ),
        Index("ix_documents_client_created", "client_id", "created_at", "id"),
        Index("ix_documents_deal_created", "deal_id", "created_at", "id"),
    )
    document_type: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(250))
    original_filename: Mapped[str] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(Text, unique=True)
    content_type: Mapped[str] = mapped_column(String(150))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    client_id: Mapped[UUID | None] = mapped_column(ForeignKey("clients.id"))
    deal_id: Mapped[UUID | None] = mapped_column(ForeignKey("deals.id"))
    # FK added by migration 0010; system invoice PDF is implemented later.
    invoice_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("invoices.id"), unique=True
    )
    uploaded_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
