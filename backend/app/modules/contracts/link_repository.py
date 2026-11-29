from sqlalchemy import select
from app.modules.contracts.models import ContractInvoiceLink
from app.modules.contracts import repository as contracts
from app.modules.invoices import repository as invoices
from app.modules.contracts.models import Contract
from app.modules.invoices.models import Invoice
from app.modules.audit.models import AuditLog


def get_link(db, contract_id, invoice_id):
    return db.scalar(
        select(ContractInvoiceLink).where(
            ContractInvoiceLink.contract_id == contract_id,
            ContractInvoiceLink.invoice_id == invoice_id,
        )
    )


def has_invoice_links(db, invoice_id):
    return (
        db.scalar(
            select(ContractInvoiceLink.id)
            .where(ContractInvoiceLink.invoice_id == invoice_id)
            .limit(1)
        )
        is not None
    )


def invoice_list(db, actor, contract_id, page, page_size):
    query = (
        invoices.scoped(actor)
        .join(ContractInvoiceLink, ContractInvoiceLink.invoice_id == Invoice.id)
        .where(ContractInvoiceLink.contract_id == contract_id)
    )
    return invoices.page(db, query, page, page_size)


def contract_list(db, actor, invoice_id, page, page_size):
    from sqlalchemy import func

    query = (
        contracts.scoped(actor)
        .join(ContractInvoiceLink, ContractInvoiceLink.contract_id == Contract.id)
        .where(ContractInvoiceLink.invoice_id == invoice_id)
    )
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(
        query.order_by(Contract.created_at.desc(), Contract.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return dict(items=rows, total=total, page=page, page_size=page_size)


def audit(db, actor, action, link):
    db.add(
        AuditLog(
            user_id=actor.id,
            action=action,
            entity_type="contract_invoice_link",
            entity_id=link.id,
            new_values=(
                {
                    "contract_id": str(link.contract_id),
                    "invoice_id": str(link.invoice_id),
                }
                if action.endswith("created")
                else None
            ),
            old_values=(
                {
                    "contract_id": str(link.contract_id),
                    "invoice_id": str(link.invoice_id),
                }
                if action.endswith("removed")
                else None
            ),
        )
    )
