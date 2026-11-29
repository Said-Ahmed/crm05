from concurrent.futures import ThreadPoolExecutor
from queue import Queue
from uuid import uuid4
import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session
from app.core.exceptions import DomainError
from app.modules.invoices.models import InvoiceSequence
from app.modules.invoices.numbering import reserve_number, MAX_COUNTER
from test_deal_concurrency import wait_for_block


@pytest.mark.parametrize(
    "prefix,year",
    [
        ("", 2026),
        ("x" * 31, 2026),
        ("../x", 2026),
        ("INV", 0),
        ("INV", 10000),
        ("INV", True),
    ],
)
def test_invalid_number_configuration(db_session, prefix, year):
    with pytest.raises(DomainError) as error:
        reserve_number(db_session, prefix, year)
    assert error.value.status_code == 422


def test_sequence_partition_padding_and_rollback(db_session):
    prefix = uuid4().hex[:20]
    assert reserve_number(db_session, prefix, 2026) == f"{prefix}-2026-000001"
    assert reserve_number(db_session, prefix, 2026) == f"{prefix}-2026-000002"
    assert reserve_number(db_session, prefix, 2027) == f"{prefix}-2027-000001"
    with db_session.begin_nested() as transaction:
        assert reserve_number(db_session, prefix, 2026).endswith("000003")
        transaction.rollback()
    assert reserve_number(db_session, prefix, 2026).endswith("000003")
    row = db_session.scalar(
        select(InvoiceSequence).where(
            InvoiceSequence.prefix == prefix, InvoiceSequence.year == 2026
        )
    )
    row.current_value = 999999
    db_session.flush()
    assert reserve_number(db_session, prefix, 2026).endswith("1000000")
    db_session.refresh(row)
    row.current_value = MAX_COUNTER
    db_session.flush()
    with pytest.raises(DomainError) as error:
        reserve_number(db_session, prefix, 2026)
    assert error.value.code == "INVOICE_NUMBER_EXHAUSTED"


@pytest.mark.parametrize("existing", [False, True])
def test_concurrent_allocations_on_first_and_existing_year(db_engine, existing):
    prefix = uuid4().hex[:20]
    pids = Queue()
    if existing:
        with Session(db_engine) as db:
            reserve_number(db, prefix, 2026)
            db.commit()

    def allocate():
        with Session(db_engine) as db:
            db.execute(text("SET LOCAL statement_timeout='15s'"))
            pids.put(db.scalar(text("SELECT pg_backend_pid()")))
            number = reserve_number(db, prefix, 2026)
            db.commit()
            return number

    try:
        with Session(db_engine) as db, ThreadPoolExecutor(max_workers=1) as pool:
            number = reserve_number(db, prefix, 2026)
            future = pool.submit(allocate)
            try:
                wait_for_block(db_engine, pids.get(timeout=5))
            finally:
                db.commit()
            other = future.result(timeout=20)
            assert number.endswith("000002" if existing else "000001")
            assert other.endswith("000003" if existing else "000002")
    finally:
        with db_engine.begin() as db:
            db.execute(delete(InvoiceSequence).where(InvoiceSequence.prefix == prefix))
