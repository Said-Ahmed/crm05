import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
import pytest
from sqlalchemy import text, select
from sqlalchemy.exc import IntegrityError
from app.modules.invoices.models import Invoice, InvoiceItem, InvoiceSequence
from app.modules.documents.models import Document
from app.modules.contracts.models import Contract, ContractInvoiceLink


def test_invoice_and_link_migrations_preserve_existing_contract(db_engine):
    def migrate(*args):
        subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=Path(__file__).parents[1],
            env=dict(os.environ, DATABASE_URL=os.environ["CRM_TEST_DATABASE_URL"]),
            check=True,
        )

    migrate("downgrade", "0009")
    actor, client, document, contract, invoice = (
        uuid4(),
        uuid4(),
        uuid4(),
        uuid4(),
        uuid4(),
    )
    try:
        with db_engine.begin() as db:
            db.execute(
                text(
                    "INSERT INTO users(id,email,password_hash,full_name,role) VALUES(:id,:email,'test-only','Invoice migration','admin')"
                ),
                dict(id=actor, email=f"{actor}@example.com"),
            )
            db.execute(
                text(
                    "INSERT INTO clients(id,client_type,display_name,created_by) VALUES(:id,'company','Existing',:actor)"
                ),
                dict(id=client, actor=actor),
            )
            db.execute(
                text(
                    "INSERT INTO documents(id,document_type,title,original_filename,storage_key,content_type,size_bytes,client_id,uploaded_by) VALUES(:id,'contract','Existing','a.pdf',:key,'application/pdf',1,:client,:actor)"
                ),
                dict(id=document, key=str(document), client=client, actor=actor),
            )
            db.execute(
                text(
                    "INSERT INTO contracts(id,document_id,client_id,created_by) VALUES(:id,:document,:client,:actor)"
                ),
                dict(id=contract, document=document, client=client, actor=actor),
            )
            before = db.execute(
                text("SELECT * FROM contracts WHERE id=:id"), dict(id=contract)
            ).one()
        migrate("upgrade", "0010")
        with db_engine.begin() as db:
            row = db.execute(
                text(
                    "INSERT INTO invoices(id,client_id,created_by) VALUES(:id,:client,:actor) RETURNING currency,status,total,created_at"
                ),
                dict(id=invoice, client=client, actor=actor),
            ).one()
            assert (
                row.currency == "RUB"
                and row.status == "draft"
                and row.total == 0
                and row.created_at.tzinfo
            )
        migrate("upgrade", "head")
        migrate("upgrade", "head")
        migrate("check")
        with db_engine.begin() as db:
            assert (
                db.execute(
                    text("SELECT * FROM contracts WHERE id=:id"), dict(id=contract)
                ).one()
                == before
            )
            db.execute(
                text(
                    "INSERT INTO contract_invoice_links(id,contract_id,invoice_id,created_by) VALUES(:id,:contract,:invoice,:actor)"
                ),
                dict(id=uuid4(), contract=contract, invoice=invoice, actor=actor),
            )
        migrate("downgrade", "0010")
        with db_engine.connect() as db:
            assert (
                db.scalar(text("SELECT to_regclass('contract_invoice_links')")) is None
            )
            assert (
                db.scalar(
                    text("SELECT id FROM invoices WHERE id=:id"), dict(id=invoice)
                )
                == invoice
            )
        migrate("downgrade", "0009")
        with db_engine.connect() as db:
            assert db.scalar(text("SELECT to_regclass('invoices')")) is None
            assert (
                db.execute(
                    text("SELECT * FROM contracts WHERE id=:id"), dict(id=contract)
                ).one()
                == before
            )
        migrate("upgrade", "head")
    finally:
        migrate("upgrade", "head")
        with db_engine.begin() as db:
            db.execute(
                text("DELETE FROM contract_invoice_links WHERE contract_id=:id"),
                dict(id=contract),
            )
            db.execute(text("DELETE FROM contracts WHERE id=:id"), dict(id=contract))
            db.execute(text("DELETE FROM documents WHERE id=:id"), dict(id=document))
            db.execute(
                text("DELETE FROM invoice_items WHERE invoice_id=:id"), dict(id=invoice)
            )
            db.execute(text("DELETE FROM invoices WHERE id=:id"), dict(id=invoice))
            db.execute(text("DELETE FROM clients WHERE id=:id"), dict(id=client))
            db.execute(text("DELETE FROM users WHERE id=:id"), dict(id=actor))


@pytest.mark.parametrize(
    "change",
    [
        "currency='GBP'",
        "total=-1",
        "total='NaN'",
        "status='overdue'",
        "status='issued'",
        "client_id='00000000-0000-0000-0000-000000000001'",
    ],
)
def test_invoice_database_constraints(db_session, deal_data, change):
    invoice = Invoice(
        client_id=deal_data["client"].id, created_by=deal_data["admin"].id
    )
    db_session.add(invoice)
    db_session.flush()
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.execute(
            text(f"UPDATE invoices SET {change} WHERE id=:id"), dict(id=invoice.id)
        )


@pytest.mark.parametrize(
    "change",
    [
        "quantity=0",
        "quantity='NaN'",
        "unit_price=-1",
        "line_total=-1",
        "position=-1",
        "description=' '",
    ],
)
def test_item_database_constraints(db_session, deal_data, change):
    invoice = Invoice(
        client_id=deal_data["client"].id, created_by=deal_data["admin"].id
    )
    db_session.add(invoice)
    db_session.flush()
    from decimal import Decimal

    item = InvoiceItem(
        invoice_id=invoice.id,
        description="A",
        quantity=Decimal(1),
        unit_price=Decimal(1),
        line_total=Decimal(1),
    )
    db_session.add(item)
    db_session.flush()
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.execute(
            text(f"UPDATE invoice_items SET {change} WHERE id=:id"), dict(id=item.id)
        )


def test_links_and_sequence_uniqueness_and_document_invoice_fk(db_session, deal_data):
    actor = deal_data["admin"]
    client = deal_data["client"]
    document = Document(
        document_type="contract",
        title="A",
        original_filename="a.pdf",
        storage_key=str(uuid4()),
        content_type="application/pdf",
        size_bytes=1,
        client_id=client.id,
        uploaded_by=actor.id,
    )
    db_session.add(document)
    db_session.flush()
    contract = Contract(
        document_id=document.id, client_id=client.id, created_by=actor.id
    )
    invoice = Invoice(client_id=client.id, created_by=actor.id)
    db_session.add_all([contract, invoice])
    db_session.flush()
    link = ContractInvoiceLink(
        contract_id=contract.id, invoice_id=invoice.id, created_by=actor.id
    )
    sequence = InvoiceSequence(prefix="INV", year=2026)
    db_session.add_all([link, sequence])
    db_session.flush()
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(
            ContractInvoiceLink(
                contract_id=contract.id, invoice_id=invoice.id, created_by=actor.id
            )
        )
        db_session.flush()
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(InvoiceSequence(prefix="INV", year=2026))
        db_session.flush()
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.execute(
            text("UPDATE documents SET invoice_id=:invoice WHERE id=:id"),
            dict(invoice=uuid4(), id=document.id),
        )
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.execute(
            text("UPDATE invoice_sequences SET current_value=-1 WHERE id=:id"),
            dict(id=sequence.id),
        )
