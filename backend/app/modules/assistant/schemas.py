from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.modules.dashboard.schemas import DashboardFilters
from app.shared.currencies import CurrencyCode


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Ask(Strict):
    message: str = Field(min_length=1, max_length=4000)
    client_id: UUID | None = None
    deal_id: UUID | None = None

    @model_validator(mode="after")
    def one_context(self):
        if self.client_id and self.deal_id:
            raise ValueError("Choose one context")
        return self


class Search(Strict):
    q: str = Field(default="", max_length=320)


class ClientId(Strict):
    client_id: UUID


class DealId(Strict):
    deal_id: UUID


class InvoiceId(Strict):
    invoice_id: UUID


class Deals(Search):
    client_id: UUID | None = None
    currency: CurrencyCode | None = None
    stage_code: str | None = Field(None, max_length=50)


class Invoices(Strict):
    status: Literal["draft", "issued", "paid", "cancelled", "overdue"] | None = None
    client_id: UUID | None = None
    deal_id: UUID | None = None
    currency: CurrencyCode | None = None


class Documents(Strict):
    query: str = Field(min_length=1, max_length=320)
    client_id: UUID | None = None
    deal_id: UUID | None = None


class Analytics(DashboardFilters):
    section: Literal["summary", "stages", "sales", "revenue"] = "summary"


class IndexRequest(Strict):
    document_id: UUID | None = None


class Source(Strict):
    id: str
    title: str
    url: str
    locator: str | None = None
    quote: str | None = None


class ModelAnswer(Strict):
    answer: str = Field(min_length=1, max_length=16000)
    source_ids: list[str] = Field(default_factory=list, max_length=60)


class Answer(Strict):
    answer: str
    sources: list[Source]
    warnings: list[str]
    model: str


class IndexItem(Strict):
    document_id: UUID
    status: Literal["indexed", "partial", "empty", "failed"]
    chunk_count: int


class IndexResponse(Strict):
    items: list[IndexItem]
    remaining: int
