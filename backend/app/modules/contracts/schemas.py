from datetime import date, datetime
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, model_validator


class ContractFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    contract_number: str | None = Field(None, min_length=1, max_length=100)
    contract_date: date | None = None
    valid_until: date | None = None


class ContractCreate(ContractFields):
    document_id: UUID
    client_id: UUID
    deal_id: UUID | None = None

    @model_validator(mode="after")
    def dates_order(self):
        if (
            self.contract_date
            and self.valid_until
            and self.contract_date > self.valid_until
        ):
            raise ValueError("Invalid validity period")
        return self


class ContractUpdate(ContractFields):
    pass


class ContractResponse(ContractFields):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    document_id: UUID
    client_id: UUID
    deal_id: UUID | None
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None


class ContractList(BaseModel):
    items: list[ContractResponse]
    total: int
    page: int
    page_size: int
