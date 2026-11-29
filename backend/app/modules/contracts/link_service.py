from app.core.exceptions import DomainError
from app.modules.deals.service import begin_write
from app.modules.contracts import service as contracts
from app.modules.invoices import service as invoices
from app.modules.documents.service import get_document
from app.modules.contracts.models import ContractInvoiceLink
from app.modules.contracts import link_repository as repo


def change_link(db, contract_id, invoice_id, actor, remove=False):
    begin_write(db, actor)
    contract = contracts.get_contract(db, contract_id, actor, lock=True)
    invoice = invoices.get_invoice(db, invoice_id, actor, lock=True)
    link = repo.get_link(db, contract.id, invoice.id)
    if remove:
        if link is not None:
            repo.audit(db, actor, "contract_invoice_link.removed", link)
            db.delete(link)
        db.commit()
        return None
    if contract.client_id != invoice.client_id:
        raise DomainError(
            "CONTRACT_CLIENT_MISMATCH", "Клиенты договора и счёта не совпадают", 409
        )
    if link is not None:
        db.commit()
        return link
    if contract.archived_at is not None:
        raise DomainError("CONTRACT_ARCHIVED", "Нельзя связать архивный договор", 409)
    document = get_document(db, contract.document_id, actor, lock=True)
    contracts.editable(db, document, actor)
    invoices.validate_context(db, invoice.client_id, invoice.deal_id, actor)
    link = ContractInvoiceLink(
        contract_id=contract.id, invoice_id=invoice.id, created_by=actor.id
    )
    db.add(link)
    db.flush()
    repo.audit(db, actor, "contract_invoice_link.created", link)
    # Serialize before commit (also supports sessions with expire_on_commit=True).
    result = dict(
        id=link.id,
        contract_id=link.contract_id,
        invoice_id=link.invoice_id,
        created_by=link.created_by,
        created_at=link.created_at,
    )
    db.commit()
    return result


def list_invoices(db, contract_id, actor, page, page_size):
    contracts.get_contract(db, contract_id, actor)
    result = repo.invoice_list(db, actor, contract_id, page, page_size)
    from app.modules.invoices.workflow import decorate

    decorate(db, result["items"])
    return result


def list_contracts(db, invoice_id, actor, page, page_size):
    invoices.get_invoice(db, invoice_id, actor)
    return repo.contract_list(db, actor, invoice_id, page, page_size)
