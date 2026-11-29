"""Number allocation participates in the caller's issue transaction."""

import re
from uuid import uuid4
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from app.core.exceptions import DomainError
from app.modules.invoices.models import InvoiceSequence

MAX_COUNTER = 9223372036854775807


def reserve_number(db, prefix: str, year: int) -> str:
    if (
        not isinstance(prefix, str)
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,29}", prefix)
        or isinstance(year, bool)
        or not isinstance(year, int)
        or not 1 <= year <= 9999
    ):
        raise DomainError(
            "VALIDATION_ERROR", "Некорректные префикс или год номера счёта", 422
        )
    # INSERT's unique conflict waits for the competing transaction; UPDATE locks
    # the existing row. There is no read-then-insert gap on first use of a year.
    statement = insert(InvoiceSequence).values(
        id=uuid4(), prefix=prefix, year=year, current_value=1
    )
    statement = statement.on_conflict_do_update(
        constraint="uq_invoice_sequences_prefix_year",
        set_={
            "current_value": InvoiceSequence.current_value + 1,
            "updated_at": func.now(),
        },
        where=InvoiceSequence.current_value < MAX_COUNTER,
    ).returning(InvoiceSequence.current_value)
    value = db.scalar(statement)
    if value is None:
        raise DomainError(
            "INVOICE_NUMBER_EXHAUSTED", "Исчерпан диапазон нумерации счетов", 409
        )
    # Six digits is minimum padding, not a limit or permission to wrap counters.
    return f"{prefix}-{year:04d}-{value:06d}"
