from pydantic import BaseModel, ConfigDict
from app.shared.currencies import CurrencyCode


class CurrencyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    code: CurrencyCode
    name: str
    symbol: str


class CurrencyList(BaseModel):
    items: list[CurrencyResponse]
    total: int
    page: int
    page_size: int
