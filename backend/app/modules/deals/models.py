from datetime import date, datetime
from decimal import Decimal
from uuid import UUID
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    column,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates
from app.shared.models import ArchiveMixin, Base, TimestampMixin, UUIDMixin
from app.shared.currencies import SUPPORTED_CURRENCY_CODES, validate_currency
from app.modules.deals.validation import validate_amount, utc_datetime
from app.modules.clients.models import Client, Contact
from app.modules.users.models import User


class DealStage(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "deal_stages"
    __table_args__ = (
        CheckConstraint("code ~ '^[a-z][a-z0-9_]{0,49}$'", name="stage_code"),
        CheckConstraint("length(trim(name)) > 0", name="stage_name_not_blank"),
        CheckConstraint("position > 0", name="stage_position_positive"),
        CheckConstraint("NOT (is_won AND is_lost)", name="stage_terminal_exclusive"),
        CheckConstraint(
            "is_won = (code = 'won') AND is_lost = (code = 'lost')",
            name="stage_terminal_codes",
        ),
        CheckConstraint(
            "is_system = (code IN ('new','negotiation','commercial_offer','won','lost'))",
            name="stage_system_codes",
        ),
        UniqueConstraint(
            "position",
            name="uq_deal_stages_position",
            deferrable=True,
            initially="IMMEDIATE",
        ),
        Index(
            "uq_deal_stages_won", "is_won", unique=True, postgresql_where=text("is_won")
        ),
        Index(
            "uq_deal_stages_lost",
            "is_lost",
            unique=True,
            postgresql_where=text("is_lost"),
        ),
    )
    code: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    position: Mapped[int] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true"
    )
    is_won: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    is_lost: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    is_system: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )


class Deal(UUIDMixin, TimestampMixin, ArchiveMixin, Base):
    __tablename__ = "deals"
    __table_args__ = (
        CheckConstraint("length(trim(title)) > 0", name="deal_title_not_blank"),
        CheckConstraint(
            "amount >= 0 AND amount <> 'NaN'::numeric", name="deal_amount_nonnegative"
        ),
        CheckConstraint(
            column("currency").in_(SUPPORTED_CURRENCY_CODES),
            name="deal_currency_supported",
        ),
        ForeignKeyConstraint(
            ["contact_id", "client_id"],
            ["contacts.id", "contacts.client_id"],
            name="fk_deals_contact_client_contacts",
        ),
        Index("ix_deals_owner_user_id_stage_id", "owner_user_id", "stage_id"),
    )
    title: Mapped[str] = mapped_column(String(250))
    client_id: Mapped[UUID] = mapped_column(ForeignKey("clients.id"), index=True)
    contact_id: Mapped[UUID | None] = mapped_column(index=True)
    owner_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    stage_id: Mapped[UUID] = mapped_column(ForeignKey("deal_stages.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), default=Decimal("0.00"), server_default="0"
    )
    currency: Mapped[str] = mapped_column(
        String(3), server_default=text("crm_default_currency()")
    )
    expected_close_date: Mapped[date | None] = mapped_column(Date, index=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lost_reason: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    # Explicit foreign_keys avoid treating client_id as writable via both links.
    client = relationship(Client, foreign_keys=[client_id])
    contact = relationship(
        Contact,
        foreign_keys=[contact_id],
        primaryjoin="and_(Deal.contact_id == Contact.id, Deal.client_id == Contact.client_id)",
    )
    owner = relationship(User, foreign_keys=[owner_user_id])
    creator = relationship(User, foreign_keys=[created_by])
    stage = relationship("DealStage", foreign_keys=[stage_id])

    @validates("amount")
    def check_amount(self, key, value):
        return validate_amount(value)

    @validates("currency")
    def check_currency(self, key, value):
        return validate_currency(value)

    @validates("closed_at", "archived_at")
    def check_utc_datetime(self, key, value):
        return utc_datetime(value)


Index("ix_deals_created_at", Deal.created_at)


class DealStageHistory(UUIDMixin, Base):
    __tablename__ = "deal_stage_history"
    __table_args__ = (
        Index("ix_deal_stage_history_deal_changed", "deal_id", "changed_at", "id"),
    )
    deal_id: Mapped[UUID] = mapped_column(ForeignKey("deals.id"))
    previous_stage_id: Mapped[UUID | None] = mapped_column(ForeignKey("deal_stages.id"))
    new_stage_id: Mapped[UUID] = mapped_column(ForeignKey("deal_stages.id"))
    changed_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    reason: Mapped[str | None] = mapped_column(Text)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )

    actor = relationship(User, foreign_keys=[changed_by])
    previous_stage = relationship(DealStage, foreign_keys=[previous_stage_id])
    new_stage = relationship(DealStage, foreign_keys=[new_stage_id])
