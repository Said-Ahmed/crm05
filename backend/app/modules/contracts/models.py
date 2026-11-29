from datetime import date, datetime
from uuid import UUID
from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column
from app.shared.models import Base, UUIDMixin, TimestampMixin, ArchiveMixin


class Contract(UUIDMixin, TimestampMixin, ArchiveMixin, Base):
    __tablename__ = "contracts"
    __table_args__ = (
        CheckConstraint(
            "valid_until IS NULL OR contract_date IS NULL OR valid_until >= contract_date",
            name="validity_dates",
        ),
        CheckConstraint(
            "contract_number IS NULL OR length(trim(contract_number)) > 0",
            name="number_not_blank",
        ),
        Index("ix_contracts_client_created", "client_id", "created_at", "id"),
        Index("ix_contracts_deal_created", "deal_id", "created_at", "id"),
    )
    document_id: Mapped[UUID] = mapped_column(ForeignKey("documents.id"), unique=True)
    contract_number: Mapped[str | None] = mapped_column(String(100))
    contract_date: Mapped[date | None] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date)
    client_id: Mapped[UUID] = mapped_column(ForeignKey("clients.id"))
    deal_id: Mapped[UUID | None] = mapped_column(ForeignKey("deals.id"))
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)


class ContractInvoiceLink(UUIDMixin, Base):
    __tablename__ = "contract_invoice_links"
    __table_args__ = (
        UniqueConstraint(
            "contract_id",
            "invoice_id",
            name="uq_contract_invoice_links_contract_invoice",
        ),
        Index("ix_contract_invoice_links_invoice_id", "invoice_id"),
    )
    contract_id: Mapped[UUID] = mapped_column(ForeignKey("contracts.id"))
    invoice_id: Mapped[UUID] = mapped_column(ForeignKey("invoices.id"))
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
