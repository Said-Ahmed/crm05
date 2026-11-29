from datetime import datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, model_validator

DocumentType = Literal["contract", "invoice", "commercial_offer"]


class DocumentUpload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    document_type: Literal["contract", "commercial_offer"]
    title: str = Field(min_length=1, max_length=250)
    client_id: UUID | None = None
    deal_id: UUID | None = None

    @model_validator(mode="after")
    def context_required(self):
        if self.client_id is None and self.deal_id is None:
            raise ValueError("A client or deal is required")
        return self


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    document_type: DocumentType
    title: str
    original_filename: str
    content_type: str
    size_bytes: int
    client_id: UUID | None
    deal_id: UUID | None
    invoice_id: UUID | None
    uploaded_by: UUID
    created_at: datetime
    archived_at: datetime | None


class DocumentList(BaseModel):
    items: list[DocumentResponse]
    total: int
    page: int
    page_size: int
