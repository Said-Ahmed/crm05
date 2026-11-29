from app.core.exceptions import DomainError
from app.core.permissions import check_roles
from app.modules.deals import service as deals
from app.modules.documents import service as documents
from app.modules.contracts import repository as repo
from app.modules.contracts.models import Contract
from app.modules.contracts.schemas import ContractResponse
from app.modules.users.models import Role


def snapshot(contract):
    return ContractResponse.model_validate(contract).model_dump(mode="json")


def get_contract(db, contract_id, actor, lock=False):
    check_roles(actor, *Role)
    row = repo.get_contract(db, contract_id, actor, lock)
    if row is None:
        raise DomainError("NOT_FOUND", "Ресурс не найден", 404)
    return row


def editable(db, document, actor):
    if document.archived_at is not None:
        raise DomainError(
            "DOCUMENT_ARCHIVED", "Архивный документ недоступен для редактирования", 409
        )
    # Same reference checks and locks as upload, using persisted context.
    documents.validate_context(db, document, actor)


def create_contract(db, payload, actor):
    deals.begin_write(db, actor)
    document = documents.get_document(db, payload.document_id, actor, lock=True)
    if document.document_type != "contract":
        raise DomainError("DOCUMENT_TYPE_MISMATCH", "Требуется файл договора", 409)
    editable(db, document, actor)
    if repo.for_document(db, document.id) is not None:
        raise DomainError(
            "CONTRACT_EXISTS", "Для документа уже создана карточка договора", 409
        )
    # Never create a separate permission context for metadata and its private file.
    if payload.deal_id != document.deal_id:
        raise DomainError(
            "DOCUMENT_CONTEXT_MISMATCH",
            "Сделка договора не совпадает со сделкой документа",
            409,
        )
    if document.client_id is not None and payload.client_id != document.client_id:
        raise DomainError(
            "DOCUMENT_CLIENT_MISMATCH",
            "Клиент договора не совпадает с клиентом документа",
            409,
        )
    if payload.deal_id is not None:
        deal = deals.get_deal(db, payload.deal_id, actor, lock=True)
        if deal.client_id != payload.client_id:
            raise DomainError(
                "DOCUMENT_CLIENT_MISMATCH",
                "Клиент договора не совпадает с клиентом сделки",
                409,
            )
    contract = Contract(**payload.model_dump(), created_by=actor.id)
    db.add(contract)
    db.flush()
    result = snapshot(contract)
    repo.audit(db, actor, "contract.created", contract, new=result)
    db.commit()
    return result


def update_contract(db, contract_id, payload, actor):
    deals.begin_write(db, actor)
    contract = get_contract(db, contract_id, actor, lock=True)
    document = documents.get_document(db, contract.document_id, actor, lock=True)
    editable(db, document, actor)
    if contract.archived_at is not None:
        raise DomainError(
            "CONTRACT_ARCHIVED", "Архивный договор недоступен для редактирования", 409
        )
    changes = payload.model_dump(exclude_unset=True)
    start = changes.get("contract_date", contract.contract_date)
    end = changes.get("valid_until", contract.valid_until)
    if start is not None and end is not None and start > end:
        raise DomainError("VALIDATION_ERROR", "Окончание договора раньше его даты", 422)
    changed = {
        key: value for key, value in changes.items() if getattr(contract, key) != value
    }
    if changed:
        old = snapshot(contract)
        for key, value in changed.items():
            setattr(contract, key, value)
        db.flush()
        repo.audit(
            db, actor, "contract.updated", contract, old=old, new=snapshot(contract)
        )
    result = snapshot(contract)
    db.commit()
    return result


def list_contracts(
    db, actor, page, page_size, client_id=None, deal_id=None, document_id=None
):
    check_roles(actor, *Role)
    if client_id is not None:
        from app.modules.clients.service import get_client

        get_client(db, client_id, actor)
    if deal_id is not None:
        deals.get_deal(db, deal_id, actor)
    if document_id is not None:
        documents.get_document(db, document_id, actor)
    return repo.list_contracts(
        db, actor, page, page_size, client_id, deal_id, document_id
    )
