from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID
from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    model_validator,
    field_serializer,
)
from app.modules.deals.validation import DealAmount
from app.shared.currencies import CurrencyCode


from app.modules.invoices.validation import validate_quantity

Quantity = Annotated[
    Decimal,
    BeforeValidator(validate_quantity),
    Field(gt=0, max_digits=15, decimal_places=3),
]


class ItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    description: str = Field(min_length=1, max_length=500)
    quantity: Quantity
    unit_price: DealAmount


class DraftFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    currency: CurrencyCode | None = None
    due_date: date | None = None
    notes: str | None = Field(None, max_length=10000)
    items: list[ItemCreate] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def currency_not_null(self):
        if "currency" in self.model_fields_set and self.currency is None:
            raise ValueError("Currency cannot be null")
        return self


class InvoiceCreate(DraftFields):
    client_id: UUID
    deal_id: UUID | None = None


class InvoiceFromDeal(DraftFields):
    pass


class InvoiceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    client_id: UUID | None = None
    deal_id: UUID | None = None
    currency: CurrencyCode | None = None
    due_date: date | None = None
    notes: str | None = Field(None, max_length=10000)
    items: list[ItemCreate] | None = Field(None, max_length=200)

    @model_validator(mode="after")
    def required_not_null(self):
        for name in ("client_id", "currency", "items"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class ItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    description: str
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal
    position: int

    @field_serializer("quantity")
    def quantity_string(self, value):
        return format(value, ".3f")

    @field_serializer("unit_price", "line_total")
    def money_string(self, value):
        return format(value, ".2f")


class InvoiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    invoice_number: str | None
    client_id: UUID
    deal_id: UUID | None
    status: Literal["draft", "issued", "paid", "cancelled"]
    issue_date: date | None
    due_date: date | None
    paid_at: datetime | None
    currency: CurrencyCode
    total: Decimal
    notes: str | None
    billing_snapshot: dict | None
    company_snapshot: dict | None = None
    cancel_reason: str | None = None
    overdue: bool = False
    business_timezone: str | None = None
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    issued_at: datetime | None
    cancelled_at: datetime | None
    items: list[ItemResponse]

    @field_serializer("total")
    def money_string(self, value):
        return format(value, ".2f")


class InvoiceList(BaseModel):
    items: list[InvoiceResponse]
    total: int
    page: int
    page_size: int


class InvoiceCancel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    reason: str = Field(min_length=1, max_length=4000)


class InvoicePreview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[ItemCreate] = Field(max_length=200)
