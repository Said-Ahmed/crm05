from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Annotated
from pydantic import BeforeValidator, Field

MAX_AMOUNT = Decimal("9999999999999.99")


def validate_amount(value):
    if isinstance(value, (float, bool)) or not isinstance(value, (Decimal, str, int)):
        raise ValueError("Use Decimal or a decimal string for money")
    try:
        amount = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("Invalid amount") from exc
    if not amount.is_finite() or amount < 0 or amount > MAX_AMOUNT:
        raise ValueError("Amount is outside NUMERIC(15,2) range")
    if amount != amount.quantize(Decimal("0.01")):
        raise ValueError("Amount must have at most two decimal places")
    return amount


def utc_datetime(value):
    if value is not None:
        if not isinstance(value, datetime):
            raise ValueError("Datetime required")
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Timezone-aware datetime required")
        return value.astimezone(timezone.utc)
    return None


DealAmount = Annotated[
    Decimal,
    BeforeValidator(validate_amount),
    Field(ge=0, max_digits=15, decimal_places=2),
]
