from decimal import Decimal, InvalidOperation


def validate_quantity(value):
    if isinstance(value, (float, bool)) or not isinstance(value, (Decimal, str, int)):
        raise ValueError("Use Decimal or decimal strings")
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("Invalid quantity") from exc
    if not number.is_finite() or not 0 < number <= Decimal("999999999999.999"):
        raise ValueError("Quantity outside NUMERIC(15,3)")
    if number != number.quantize(Decimal(".001")):
        raise ValueError("Quantity must have at most three decimals")
    return number
