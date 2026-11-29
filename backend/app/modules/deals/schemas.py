from datetime import date
from uuid import UUID
from pydantic import AwareDatetime, BaseModel, ConfigDict
from app.shared.currencies import CurrencyCode
from app.modules.deals.validation import DealAmount


class DealResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")
    id: UUID
    title: str
    client_id: UUID
    contact_id: UUID | None
    owner_user_id: UUID
    stage_id: UUID
    amount: DealAmount
    currency: CurrencyCode
    expected_close_date: date | None
    closed_at: AwareDatetime | None
    lost_reason: str | None
    description: str | None
    created_by: UUID
    created_at: AwareDatetime
    updated_at: AwareDatetime
    archived_at: AwareDatetime | None
