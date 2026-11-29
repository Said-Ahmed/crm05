from datetime import date, datetime
from decimal import Decimal
from uuid import UUID
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates
from app.shared.models import Base, UUIDMixin, TimestampMixin
from app.shared.currencies import validate_currency
from app.modules.deals.validation import validate_amount
from app.modules.invoices.validation import validate_quantity


class Invoice(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft','issued','paid','cancelled')", name="status"
        ),
        CheckConstraint(
            "status = 'draft' OR invoice_number IS NOT NULL", name="number_required"
        ),
        CheckConstraint("currency IN ('RUB','EUR','USD')", name="currency_supported"),
        CheckConstraint(
            "total >= 0 AND total <> 'NaN'::numeric", name="total_nonnegative"
        ),
        Index("ix_invoices_client_created", "client_id", "created_at", "id"),
        Index("ix_invoices_deal_created", "deal_id", "created_at", "id"),
    )
    invoice_number: Mapped[str | None] = mapped_column(String(80), unique=True)
    client_id: Mapped[UUID] = mapped_column(ForeignKey("clients.id"))
    deal_id: Mapped[UUID | None] = mapped_column(ForeignKey("deals.id"))
    status: Mapped[str] = mapped_column(
        String(20), default="draft", server_default="draft"
    )
    issue_date: Mapped[date | None] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    currency: Mapped[str] = mapped_column(
        String(3), server_default=text("crm_default_currency()")
    )
    total: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), default=Decimal("0.00"), server_default="0"
    )
    notes: Mapped[str | None] = mapped_column(Text)
    billing_snapshot: Mapped[dict | None] = mapped_column(JSONB)
    company_snapshot: Mapped[dict | None] = mapped_column(JSONB)
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    items: Mapped[list["InvoiceItem"]] = relationship(
        back_populates="invoice",
        order_by="InvoiceItem.position",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    @validates("total")
    def check_total(self, key, value):
        return validate_amount(value)

    @validates("currency")
    def check_currency(self, key, value):
        return validate_currency(value)


class InvoiceItem(UUIDMixin, Base):
    __tablename__ = "invoice_items"
    __table_args__ = (
        CheckConstraint("length(trim(description)) > 0", name="description_not_blank"),
        CheckConstraint(
            "quantity > 0 AND quantity <> 'NaN'::numeric", name="quantity_positive"
        ),
        CheckConstraint(
            "unit_price >= 0 AND unit_price <> 'NaN'::numeric", name="price_nonnegative"
        ),
        CheckConstraint(
            "line_total >= 0 AND line_total <> 'NaN'::numeric", name="total_nonnegative"
        ),
        CheckConstraint("position >= 0", name="position_nonnegative"),
        UniqueConstraint(
            "invoice_id", "position", name="uq_invoice_items_invoice_position"
        ),
    )
    invoice_id: Mapped[UUID] = mapped_column(ForeignKey("invoices.id"))
    description: Mapped[str] = mapped_column(String(500))
    quantity: Mapped[Decimal] = mapped_column(Numeric(15, 3))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    line_total: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    invoice: Mapped[Invoice] = relationship(back_populates="items")

    @validates("quantity")
    def check_quantity(self, key, value):
        return validate_quantity(value)

    @validates("unit_price", "line_total")
    def check_money(self, key, value):
        return validate_amount(value)


class InvoiceSequence(UUIDMixin, Base):
    __tablename__ = "invoice_sequences"
    __table_args__ = (
        UniqueConstraint("prefix", "year", name="uq_invoice_sequences_prefix_year"),
        CheckConstraint("length(trim(prefix)) > 0", name="prefix_not_blank"),
        CheckConstraint("year BETWEEN 1 AND 9999", name="year_range"),
        CheckConstraint("current_value >= 0", name="value_nonnegative"),
    )
    prefix: Mapped[str] = mapped_column(String(30))
    year: Mapped[int] = mapped_column(SmallInteger)
    current_value: Mapped[int] = mapped_column(
        BigInteger, default=0, server_default="0"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
