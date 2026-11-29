from sqlalchemy import Boolean, CheckConstraint, Index, Integer, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column
from app.shared.models import Base, TimestampMixin, UUIDMixin


class DealStage(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "deal_stages"
    __table_args__ = (
        CheckConstraint("code ~ '^[a-z][a-z0-9_]{0,49}$'", name="stage_code"),
        CheckConstraint("length(trim(name)) > 0", name="stage_name_not_blank"),
        CheckConstraint("position > 0", name="stage_position_positive"),
        CheckConstraint("NOT (is_won AND is_lost)", name="stage_terminal_exclusive"),
        CheckConstraint("is_won = (code = 'won') AND is_lost = (code = 'lost')", name="stage_terminal_codes"),
        CheckConstraint("is_system = (code IN ('new','negotiation','commercial_offer','won','lost'))", name="stage_system_codes"),
        UniqueConstraint("position", name="uq_deal_stages_position", deferrable=True, initially="IMMEDIATE"),
        Index("uq_deal_stages_won", "is_won", unique=True, postgresql_where=text("is_won")),
        Index("uq_deal_stages_lost", "is_lost", unique=True, postgresql_where=text("is_lost")),
    )
    code: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    position: Mapped[int] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    is_won: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    is_lost: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
