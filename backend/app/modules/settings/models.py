from sqlalchemy import CheckConstraint, SmallInteger, String, Text, column
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, validates
from app.shared.models import Base, TimestampMixin
from app.shared.currencies import SUPPORTED_CURRENCY_CODES, validate_currency


class CompanySettings(TimestampMixin, Base):
    """Minimal singleton; legal details/timezone are added by later migrations."""

    __tablename__ = "company_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="company_settings_singleton"),
        CheckConstraint(
            column("default_currency").in_(SUPPORTED_CURRENCY_CODES),
            name="company_default_currency_supported",
        ),
    )
    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, default=1)
    default_currency: Mapped[str] = mapped_column(
        String(3), default="RUB", server_default="RUB"
    )

    company_name: Mapped[str | None] = mapped_column(String(200))
    legal_name: Mapped[str | None] = mapped_column(String(250))
    tax_id: Mapped[str | None] = mapped_column(String(100))
    address: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(String(320))
    timezone: Mapped[str | None] = mapped_column(String(100))
    invoice_prefix: Mapped[str | None] = mapped_column(String(30))
    bank_details: Mapped[dict | None] = mapped_column(JSONB)

    @validates("default_currency")
    def check_default_currency(self, key, value):
        return validate_currency(value)
