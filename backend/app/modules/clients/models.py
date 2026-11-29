from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.shared.models import ArchiveMixin, Base, TimestampMixin, UUIDMixin


class ClientType(StrEnum):
    COMPANY = "company"
    INDIVIDUAL = "individual"


class ClientStatus(StrEnum):
    POTENTIAL = "potential"
    ACTIVE = "active"
    REGULAR = "regular"
    INACTIVE = "inactive"
    ARCHIVED = "archived"


class Client(UUIDMixin, TimestampMixin, ArchiveMixin, Base):
    __tablename__ = "clients"
    __table_args__ = (
        CheckConstraint("client_type IN ('company', 'individual')", name="client_type"),
        CheckConstraint(
            "length(trim(display_name)) > 0", name="display_name_not_blank"
        ),
        CheckConstraint(
            "status IN ('potential','active','regular','inactive','archived')",
            name="status",
        ),
        CheckConstraint(
            "(status = 'archived') = (archived_at IS NOT NULL)", name="archive_state"
        ),
    )
    client_type: Mapped[str] = mapped_column(String(20), index=True)
    display_name: Mapped[str] = mapped_column(String(250), index=True)
    company_name: Mapped[str | None] = mapped_column(String(250))
    first_name: Mapped[str | None] = mapped_column(String(120))
    last_name: Mapped[str | None] = mapped_column(String(120))
    legal_name: Mapped[str | None] = mapped_column(String(250))
    tax_id: Mapped[str | None] = mapped_column(String(100), index=True)
    phone: Mapped[str | None] = mapped_column(String(50), index=True)
    email: Mapped[str | None] = mapped_column(String(320), index=True)
    city: Mapped[str | None] = mapped_column(String(120))
    address: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(20), default="potential", server_default="potential", index=True
    )
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    contacts: Mapped[list["Contact"]] = relationship(
        back_populates="client", passive_deletes="all"
    )


class Contact(UUIDMixin, TimestampMixin, ArchiveMixin, Base):
    __tablename__ = "contacts"
    __table_args__ = (
        CheckConstraint("length(trim(first_name)) > 0", name="first_name_not_blank"),
        UniqueConstraint("id", "client_id", name="uq_contacts_id_client_id"),
        Index(
            "uq_contacts_active_primary",
            "client_id",
            unique=True,
            postgresql_where=text("is_primary AND archived_at IS NULL"),
        ),
    )
    client_id: Mapped[UUID | None] = mapped_column(ForeignKey("clients.id"), index=True)
    first_name: Mapped[str] = mapped_column(String(120))
    last_name: Mapped[str | None] = mapped_column(String(120))
    position: Mapped[str | None] = mapped_column(String(150))
    phone: Mapped[str | None] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(String(320))
    is_primary: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    client: Mapped[Client | None] = relationship(back_populates="contacts")
