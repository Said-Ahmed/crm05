from decimal import Decimal, localcontext
import pytest
from pydantic import ValidationError
from app.modules.invoices.models import Invoice, InvoiceItem
from app.modules.invoices.schemas import ItemCreate
from app.modules.invoices.service import calculate
from app.core.exceptions import DomainError


@pytest.mark.parametrize(
    "value", [1.2, True, "NaN", "Infinity", "-1", "10000000000000", "0.001"]
)
def test_orm_rejects_invalid_money(value):
    with pytest.raises(ValueError):
        Invoice(total=value)
    with pytest.raises(ValueError):
        InvoiceItem(unit_price=value)


def test_rounding_uses_explicit_local_precision_and_round_half_up():
    items = [ItemCreate(description="A", quantity="0.5", unit_price="0.01")] * 2
    with localcontext() as context:
        context.prec = 6
        values, total = calculate(items)
        assert total == Decimal("0.02") and all(
            row["line_total"] == Decimal(".01") for row in values
        )
    with pytest.raises(DomainError):
        calculate(
            [
                ItemCreate(
                    description="Overflow",
                    quantity="999999999999.999",
                    unit_price="9999999999999.99",
                )
            ]
        )
