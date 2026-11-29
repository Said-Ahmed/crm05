from typing import Annotated, Literal
from datetime import date
from uuid import UUID
from pydantic import (
    AliasPath,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)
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


Title = Annotated[str, Field(min_length=1, max_length=250)]
DealSort = Literal[
    "created_at", "updated_at", "title", "amount", "currency", "expected_close_date"
]


class DealCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: Title
    client_id: UUID
    contact_id: UUID | None = None
    owner_user_id: UUID | None = None
    stage_id: UUID | None = None
    amount: DealAmount = Field(default="0.00", validate_default=True)
    currency: CurrencyCode | None = None
    expected_close_date: date | None = None
    description: str | None = None
    lost_reason: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def no_explicit_nulls(self):
        for field in ("owner_user_id", "stage_id", "currency"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class DealUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: Title | None = None
    client_id: UUID | None = None
    contact_id: UUID | None = None
    owner_user_id: UUID | None = None
    amount: DealAmount | None = None
    currency: CurrencyCode | None = None
    expected_close_date: date | None = None
    description: str | None = None

    @model_validator(mode="after")
    def no_required_nulls(self):
        for field in ("title", "client_id", "owner_user_id", "amount", "currency"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class DealStageChange(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    stage_id: UUID
    lost_reason: str | None = Field(default=None, min_length=1)


class DealView(DealResponse):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
    client_name: str = Field(validation_alias=AliasPath("client", "display_name"))
    owner_name: str = Field(validation_alias=AliasPath("owner", "full_name"))
    stage_name: str = Field(validation_alias=AliasPath("stage", "name"))
    contact_first_name: str | None = Field(
        default=None, validation_alias=AliasPath("contact", "first_name")
    )
    contact_last_name: str | None = Field(
        default=None, validation_alias=AliasPath("contact", "last_name")
    )


class DealList(BaseModel):
    items: list[DealView]
    total: int
    page: int
    page_size: int


class HistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    deal_id: UUID
    previous_stage_id: UUID | None
    new_stage_id: UUID
    changed_by: UUID
    reason: str | None
    changed_at: AwareDatetime


class HistoryView(HistoryResponse):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
    changed_by_name: str = Field(validation_alias=AliasPath("actor", "full_name"))
    previous_stage_name: str | None = Field(
        default=None, validation_alias=AliasPath("previous_stage", "name")
    )
    new_stage_name: str = Field(validation_alias=AliasPath("new_stage", "name"))


class HistoryList(BaseModel):
    items: list[HistoryView]
    total: int
    page: int
    page_size: int


class DealOptions(BaseModel):
    default_currency: CurrencyCode


class OwnerOption(BaseModel):
    id: UUID
    full_name: str


class OwnerOptions(BaseModel):
    items: list[OwnerOption]
    total: int
    page: int
    page_size: int
