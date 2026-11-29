from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    model_validator,
)
from app.modules.clients.models import ClientStatus, ClientType

Name = Annotated[str, Field(min_length=1, max_length=120)]
DisplayName = Annotated[str, Field(min_length=1, max_length=250)]
Email = Annotated[EmailStr, Field(max_length=320)]
EditableStatus = Literal["potential", "active", "regular", "inactive"]


class ClientFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    company_name: str | None = Field(default=None, max_length=250)
    first_name: str | None = Field(default=None, max_length=120)
    last_name: str | None = Field(default=None, max_length=120)
    legal_name: str | None = Field(default=None, max_length=250)
    tax_id: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=50)
    email: Email | None = None
    city: str | None = Field(default=None, max_length=120)
    address: str | None = None
    notes: str | None = None


class ClientCreate(ClientFields):
    client_type: ClientType
    display_name: DisplayName
    status: EditableStatus = "potential"


class ClientUpdate(ClientFields):
    client_type: ClientType | None = None
    display_name: DisplayName | None = None
    status: EditableStatus | None = None

    @model_validator(mode="after")
    def required_fields_not_null(self):
        for field in ("client_type", "display_name", "status"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class ClientResponse(ClientFields):
    model_config = ConfigDict(
        from_attributes=True, extra="forbid", str_strip_whitespace=True
    )
    id: UUID
    client_type: ClientType
    display_name: str
    status: ClientStatus
    created_by: UUID
    created_at: AwareDatetime
    updated_at: AwareDatetime
    archived_at: AwareDatetime | None


class ClientList(BaseModel):
    items: list[ClientResponse]
    total: int
    page: int
    page_size: int


ClientSort = Literal[
    "created_at",
    "updated_at",
    "display_name",
    "client_type",
    "status",
    "company_name",
    "first_name",
    "last_name",
    "email",
    "phone",
    "tax_id",
    "city",
]


class DuplicateCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    display_name: DisplayName | None = None
    email: Email | None = None
    phone: str | None = Field(default=None, max_length=50)
    tax_id: str | None = Field(default=None, max_length=100)
    exclude_client_id: UUID | None = None


class DuplicateCandidate(BaseModel):
    id: UUID
    display_name: str
    matched_fields: list[str]


class DuplicateMatches(BaseModel):
    items: list[DuplicateCandidate]
    total: int


class ClientMutationResponse(ClientResponse):
    duplicate_warning: DuplicateMatches | None = None


class ImportRowError(BaseModel):
    row: int
    field: str
    message: str


class ImportRowWarning(BaseModel):
    row: int
    existing: DuplicateMatches
    file_rows: list[int]


class ImportReport(BaseModel):
    dry_run: bool
    total_rows: int
    valid_rows: int
    imported_count: int
    can_import: bool
    requires_duplicate_confirmation: bool
    errors: list[ImportRowError]
    warnings: list[ImportRowWarning]


class ClientImportRow(ClientCreate):
    status: ClientStatus = ClientStatus.POTENTIAL


class ContactFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    client_id: UUID | None = None
    last_name: str | None = Field(default=None, max_length=120)
    position: str | None = Field(default=None, max_length=150)
    phone: str | None = Field(default=None, max_length=50)
    email: Email | None = None


class ContactCreate(ContactFields):
    first_name: Name
    is_primary: bool = False


class ContactUpdate(ContactFields):
    first_name: Name | None = None
    is_primary: bool | None = None

    @model_validator(mode="after")
    def required_fields_not_null(self):
        for field in ("first_name", "is_primary"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class ContactResponse(ContactFields):
    model_config = ConfigDict(
        from_attributes=True, extra="forbid", str_strip_whitespace=True
    )
    id: UUID
    first_name: str
    is_primary: bool
    created_at: AwareDatetime
    updated_at: AwareDatetime
    archived_at: AwareDatetime | None


class ContactList(BaseModel):
    items: list[ContactResponse]
    total: int
    page: int
    page_size: int
