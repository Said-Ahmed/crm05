"""Central supported ISO 4217 subset. Extend together with a new DB migration."""

from dataclasses import dataclass
from typing import Annotated
from pydantic import AfterValidator


@dataclass(frozen=True)
class Currency:
    code: str
    name: str
    symbol: str


CURRENCIES = (
    Currency("RUB", "Российский рубль", "₽"),
    Currency("EUR", "Евро", "€"),
    Currency("USD", "Доллар США", "$"),
)
SUPPORTED_CURRENCY_CODES = tuple(currency.code for currency in CURRENCIES)


def validate_currency(value):
    if value not in SUPPORTED_CURRENCY_CODES:
        raise ValueError("Unsupported currency code")
    return value


CurrencyCode = Annotated[str, AfterValidator(validate_currency)]
