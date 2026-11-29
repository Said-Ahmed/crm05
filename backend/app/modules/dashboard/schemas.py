"""Read-only Dashboard contracts. Aggregate money is not limited to one invoice's range."""

from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_serializer, model_validator
from app.shared.currencies import CurrencyCode


class DashboardFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    date_from: date | None = None
    date_to: date | None = None
    currency: CurrencyCode | None = None

    @model_validator(mode="after")
    def ordered_period(self):
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("Начало периода больше окончания")
        return self


class FilterContext(DashboardFilters):
    timezone: str
    business_date: date
    scope: Literal["team", "personal"]


class Value(BaseModel):
    count: int = 0
    amount: Decimal = Decimal("0.00")

    @field_serializer("amount")
    def money_string(self, value):
        return format(value, ".2f")


class CurrencyValue(Value):
    currency: str


class Stat(BaseModel):
    count: int
    by_currency: list[CurrencyValue]


class ClientStats(BaseModel):
    total: int
    new: int


class DealStats(BaseModel):
    active: Stat
    won: Stat
    lost: Stat


class InvoiceStats(BaseModel):
    issued: Stat
    paid: Stat
    overdue: Stat


class Summary(BaseModel):
    filters: FilterContext
    clients: ClientStats
    deals: DealStats
    invoices: InvoiceStats


class Invoices(BaseModel):
    filters: FilterContext
    invoices: InvoiceStats


class StageStats(Stat):
    stage_id: UUID
    stage_code: str
    stage_name: str
    position: int
    is_won: bool
    is_lost: bool


class Stages(BaseModel):
    filters: FilterContext
    items: list[StageStats]


class UserStats(DealStats):
    user_id: UUID
    full_name: str


class Sales(BaseModel):
    filters: FilterContext
    items: list[UserStats]


class RevenueMonth(BaseModel):
    month: date
    currency: str
    won: Value
    issued: Value
    paid: Value


class Revenue(BaseModel):
    filters: FilterContext
    items: list[RevenueMonth]
