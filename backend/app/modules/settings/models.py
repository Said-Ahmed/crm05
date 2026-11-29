from sqlalchemy import CheckConstraint, SmallInteger, String, column
from sqlalchemy.orm import Mapped, mapped_column, validates
from app.shared.models import Base, TimestampMixin
from app.shared.currencies import SUPPORTED_CURRENCY_CODES, validate_currency


class CompanySettings(TimestampMixin, Base):
    """Minimal singleton; legal details/timezone are added by later migrations."""
    __tablename__ = "company_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="company_settings_singleton"),
        CheckConstraint(column("default_currency").in_(SUPPORTED_CURRENCY_CODES), name="company_default_currency_supported"),
    )
    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, default=1)
    default_currency: Mapped[str] = mapped_column(String(3), default="RUB", server_default="RUB")

    @validates("default_currency")
    def check_default_currency(self, key, value):
        return validate_currency(value)
