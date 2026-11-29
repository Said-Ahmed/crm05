from datetime import datetime, timezone
from app.core.exceptions import DomainError
from app.core.permissions import check_roles
from app.modules.deals import repository as repo
from app.modules.deals.models import Deal
from app.modules.deals.schemas import DealResponse
from app.modules.deals.stage_repository import serialize_changes
from app.modules.users.models import Role
from app.modules.users.repository import serialize_user_writes


def snapshot(deal):
    return DealResponse.model_validate(deal).model_dump(mode="json")


def begin_write(db, actor):
    check_roles(actor, *Role)
    # Match stage administration's lock order; recheck role after waiting.
    serialize_user_writes(db)
    db.refresh(actor)
    check_roles(actor, *Role)
    serialize_changes(db)


def get_deal(db, deal_id, actor, lock=False):
    check_roles(actor, *Role)
    row = repo.get_deal(db, deal_id, actor, lock)
    if row is None:
        raise DomainError("NOT_FOUND", "Ресурс не найден", 404)
    return row


def editable(deal):
    if deal.archived_at is not None:
        raise DomainError(
            "DEAL_ARCHIVED", "Архивная сделка недоступна для редактирования", 409
        )


def validate_owner(db, owner_id):
    owner = repo.get_owner(db, owner_id)
    if owner is None:
        raise DomainError("NOT_FOUND", "Ответственный не найден", 404)
    if not owner.is_active:
        raise DomainError("OWNER_INACTIVE", "Ответственный заблокирован", 409)


def validate_links(db, client_id, contact_id):
    client = repo.get_client(db, client_id)
    if client is None:
        raise DomainError("NOT_FOUND", "Клиент не найден", 404)
    if client.archived_at is not None:
        raise DomainError("CLIENT_ARCHIVED", "Нельзя выбрать архивного клиента", 409)
    if contact_id is not None:
        contact = repo.get_contact(db, contact_id)
        if contact is None:
            raise DomainError("NOT_FOUND", "Контакт не найден", 404)
        if contact.archived_at is not None:
            raise DomainError(
                "CONTACT_ARCHIVED", "Нельзя выбрать архивный контакт", 409
            )
        if contact.client_id != client_id:
            raise DomainError(
                "CONTACT_CLIENT_MISMATCH", "Контакт не принадлежит клиенту сделки", 409
            )


def active_stage(db, stage_id=None):
    stage = repo.get_stage(db, stage_id)
    if stage is None:
        raise DomainError("NOT_FOUND", "Этап не найден", 404)
    if not stage.is_active:
        raise DomainError("STAGE_INACTIVE", "Нельзя выбрать неактивный этап", 409)
    return stage


def closure_values(stage, lost_reason, timestamp):
    if stage.is_lost:
        if not lost_reason:
            raise DomainError("LOST_REASON_REQUIRED", "Укажите причину проигрыша", 422)
        return timestamp, lost_reason
    if lost_reason is not None:
        raise DomainError(
            "LOST_REASON_NOT_ALLOWED",
            "Причина проигрыша допустима только для проигранного этапа",
            422,
        )
    return (timestamp if stage.is_won else None), None


def create_deal(db, payload, actor):
    begin_write(db, actor)
    owner_id = payload.owner_user_id or actor.id
    if actor.role == Role.SALES and owner_id != actor.id:
        raise DomainError("FORBIDDEN", "Нельзя назначить другого ответственного", 403)
    validate_owner(db, owner_id)
    validate_links(db, payload.client_id, payload.contact_id)
    stage = active_stage(db, payload.stage_id)
    timestamp = datetime.now(timezone.utc)
    closed_at, lost_reason = closure_values(stage, payload.lost_reason, timestamp)
    values = payload.model_dump(
        exclude={"owner_user_id", "stage_id", "currency", "lost_reason"}
    )
    # Omit currency to execute the server default reading company_settings.
    if "currency" in payload.model_fields_set:
        values["currency"] = payload.currency
    deal = Deal(
        **values,
        owner_user_id=owner_id,
        stage_id=stage.id,
        created_by=actor.id,
        closed_at=closed_at,
        lost_reason=lost_reason,
    )
    db.add(deal)
    db.flush()
    repo.add_history(db, deal, None, actor.id, timestamp, lost_reason)
    repo.audit(db, actor.id, "deal.created", deal.id, new=snapshot(deal))
    db.commit()
    return deal


def update_deal(db, deal_id, payload, actor):
    begin_write(db, actor)
    deal = get_deal(db, deal_id, actor, lock=True)
    editable(deal)
    changes = payload.model_dump(exclude_unset=True)
    if "owner_user_id" in changes:
        check_roles(actor, Role.ADMIN, Role.MANAGER)
    changed = {
        key: value for key, value in changes.items() if getattr(deal, key) != value
    }
    if not changed:
        db.commit()
        return deal
    if "client_id" in changed:
        from app.modules.documents.repository import has_deal_documents

        if has_deal_documents(db, deal.id):
            raise DomainError(
                "DOCUMENT_CLIENT_MISMATCH",
                "Нельзя сменить клиента сделки с документами",
                409,
            )
    if "client_id" in changed:
        from app.modules.invoices.repository import has_deal_invoices

        if has_deal_invoices(db, deal.id):
            raise DomainError(
                "INVOICE_CLIENT_MISMATCH",
                "Нельзя сменить клиента сделки со счетами",
                409,
            )
    if "owner_user_id" in changed:
        validate_owner(db, changed["owner_user_id"])
    if {"client_id", "contact_id"} & changed.keys():
        validate_links(
            db,
            changes.get("client_id", deal.client_id),
            changes.get("contact_id", deal.contact_id),
        )
    old = snapshot(deal)
    for key, value in changed.items():
        setattr(deal, key, value)
    db.flush()
    repo.expire_labels(db, deal)
    repo.audit(db, actor.id, "deal.updated", deal.id, old, snapshot(deal))
    db.commit()
    return deal


def list_deals(db, page, page_size, actor, **filters):
    check_roles(actor, *Role)
    for lower, upper in (("date_from", "date_to"), ("amount_min", "amount_max")):
        if (
            filters.get(lower) is not None
            and filters.get(upper) is not None
            and filters[lower] > filters[upper]
        ):
            raise DomainError(
                "VALIDATION_ERROR", "Нижняя граница фильтра больше верхней", 422
            )
    items, total = repo.list_deals(db, actor, page, page_size, **filters)
    return dict(items=items, total=total, page=page, page_size=page_size)


def list_history(db, deal_id, page, page_size, actor):
    get_deal(db, deal_id, actor)
    items, total = repo.list_history(db, deal_id, actor, page, page_size)
    return dict(items=items, total=total, page=page, page_size=page_size)


def change_stage(db, deal_id, payload, actor):
    begin_write(db, actor)
    deal = get_deal(db, deal_id, actor, lock=True)
    editable(deal)
    stage = active_stage(db, payload.stage_id)
    if deal.stage_id == stage.id:
        if payload.lost_reason is not None and payload.lost_reason != deal.lost_reason:
            raise DomainError(
                "STAGE_UNCHANGED",
                "Причина меняется только при переходе на проигранный этап",
                409,
            )
        db.commit()
        return deal
    current = repo.get_stage(db, deal.stage_id)
    if (current.is_won or current.is_lost or deal.closed_at is not None) and not (
        stage.is_won or stage.is_lost
    ):
        check_roles(actor, Role.ADMIN, Role.MANAGER)
    timestamp = datetime.now(timezone.utc)
    closed_at, lost_reason = closure_values(stage, payload.lost_reason, timestamp)
    old = snapshot(deal)
    previous = deal.stage_id
    deal.stage_id = stage.id
    deal.closed_at = closed_at
    deal.lost_reason = lost_reason
    db.flush()
    repo.expire_labels(db, deal)
    repo.add_history(db, deal, previous, actor.id, timestamp, lost_reason)
    repo.audit(db, actor.id, "deal.stage_changed", deal.id, old, snapshot(deal))
    db.commit()
    return deal


def archive_deal(db, deal_id, actor):
    begin_write(db, actor)
    check_roles(actor, Role.ADMIN, Role.MANAGER)
    deal = get_deal(db, deal_id, actor, lock=True)
    if deal.archived_at is not None:
        db.commit()
        return deal
    old = snapshot(deal)
    deal.archived_at = datetime.now(timezone.utc)
    db.flush()
    repo.audit(db, actor.id, "deal.archived", deal.id, old, snapshot(deal))
    db.commit()
    return deal


def deal_options(db, actor):
    check_roles(actor, *Role)
    currency = repo.default_currency(db)
    if currency is None:
        raise DomainError("SETTINGS_UNAVAILABLE", "Настройки компании недоступны", 503)
    return dict(default_currency=currency)


def owner_options(db, page, page_size, actor, q=None):
    check_roles(actor, Role.ADMIN, Role.MANAGER)
    return repo.owner_options(db, page, page_size, q)


def client_deals(db, client_id, page, page_size, actor):
    from app.modules.clients.service import get_client

    get_client(db, client_id, actor)
    return list_deals(db, page, page_size, actor, client_id=client_id)
