from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pydantic import BaseModel, ConfigDict, Field, EmailStr, field_validator
from app.shared.currencies import CurrencyCode


class BankDetails(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    bank_name: str | None = Field(None, max_length=250)
    bic: str | None = Field(None, pattern=r"^\d{9}$")
    settlement_account: str | None = Field(None, pattern=r"^\d{20}$")
    correspondent_account: str | None = Field(None, pattern=r"^\d{20}$")


class CompanyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    company_name: str | None = Field(None, min_length=1, max_length=200)
    legal_name: str | None = Field(None, max_length=250)
    tax_id: str | None = Field(None, max_length=100)
    address: str | None = Field(None, max_length=4000)
    phone: str | None = Field(None, max_length=50)
    email: EmailStr | None = Field(None, max_length=320)
    timezone: str | None = Field(None, max_length=100)
    invoice_prefix: str | None = Field(
        None, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,29}$"
    )
    default_currency: CurrencyCode | None = None
    bank_details: BankDetails | None = None

    @field_validator("timezone")
    @classmethod
    def iana_timezone(cls, value):
        if value is not None:
            try:
                ZoneInfo(value)
            except (ZoneInfoNotFoundError, ValueError) as exc:
                raise ValueError("Unknown IANA timezone") from exc
        return value

    @field_validator("default_currency")
    @classmethod
    def non_null_currency(cls, value):
        if value is None:
            raise ValueError("Currency cannot be null")
        return value


class CompanyResponse(CompanyUpdate):
    model_config = ConfigDict(from_attributes=True)
    id: int
