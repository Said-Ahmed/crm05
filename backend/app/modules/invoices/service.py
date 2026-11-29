from decimal import Decimal, ROUND_HALF_UP, localcontext
from app.core.exceptions import DomainError
from app.core.permissions import check_roles
from app.modules.deals import service as deals, repository as deal_repo
from app.modules.invoices import repository as repo
from app.modules.invoices.models import Invoice, InvoiceItem
from app.modules.invoices.schemas import InvoiceResponse
from app.modules.users.models import Role
from app.modules.deals.validation import MAX_AMOUNT


def snapshot(invoice):
    return InvoiceResponse.model_validate(invoice).model_dump(
        mode="json", exclude={"overdue", "business_timezone"}
    )


def response(invoice):
    return InvoiceResponse.model_validate(invoice).model_dump(mode="json")


def get_invoice(db, invoice_id, actor, lock=False):
    check_roles(actor, *Role)
    row = repo.get_invoice(db, invoice_id, actor, lock)
    if row is None:
        raise DomainError("NOT_FOUND", "Ресурс не найден", 404)
    from app.modules.invoices.workflow import decorate

    decorate(db, [row])
    return row


def validate_context(db, client_id, deal_id, actor):
    deal = None
    if deal_id is not None:
        deal = deals.get_deal(db, deal_id, actor, lock=True)
        deals.editable(deal)
        if client_id != deal.client_id:
            raise DomainError(
                "INVOICE_CLIENT_MISMATCH",
                "Клиент счёта не совпадает с клиентом сделки",
                409,
            )
    else:
        check_roles(actor, Role.ADMIN, Role.MANAGER)
    client = deal_repo.get_client(db, client_id)
    if client is None:
        raise DomainError("NOT_FOUND", "Ресурс не найден", 404)
    if client.archived_at is not None:
        raise DomainError(
            "CLIENT_ARCHIVED", "Архивный клиент недоступен для записи", 409
        )
    return deal


def calculate(items):
    values = []
    with localcontext() as context:
        context.prec = 40
        total = Decimal("0.00")
        for position, item in enumerate(items):
            line = (item.quantity * item.unit_price).quantize(
                Decimal(".01"), rounding=ROUND_HALF_UP
            )
            total += line
            if line > MAX_AMOUNT or total > MAX_AMOUNT:
                raise DomainError(
                    "AMOUNT_OVERFLOW", "Сумма счёта превышает допустимый предел", 422
                )
            values.append(dict(**item.model_dump(), line_total=line, position=position))
    return values, total


def create_invoice(db, payload, actor, from_deal=None):
    deals.begin_write(db, actor)
    values = payload.model_dump(exclude={"items", "currency"})
    if from_deal is not None:
        deal = deals.get_deal(db, from_deal, actor, lock=True)
        values.update(client_id=deal.client_id, deal_id=deal.id)
    deal = validate_context(db, values["client_id"], values.get("deal_id"), actor)
    item_values, total = calculate(payload.items)
    if "currency" in payload.model_fields_set:
        values["currency"] = payload.currency
    elif deal is not None:
        values["currency"] = deal.currency
    else:
        currency = deal_repo.default_currency(db)
        if currency is None:
            raise DomainError(
                "SETTINGS_UNAVAILABLE", "Настройки компании недоступны", 503
            )
        values["currency"] = currency
    invoice = Invoice(
        **values,
        total=total,
        created_by=actor.id,
        items=[InvoiceItem(**item) for item in item_values],
    )
    db.add(invoice)
    db.flush()
    result = snapshot(invoice)
    repo.audit(db, actor, "invoice.created", invoice, new=result)
    from app.modules.invoices.workflow import decorate

    decorate(db, [invoice])
    result = response(invoice)
    db.commit()
    return result


def update_invoice(db, invoice_id, payload, actor):
    deals.begin_write(db, actor)
    invoice = get_invoice(db, invoice_id, actor, lock=True)
    if invoice.status != "draft":
        raise DomainError(
            "INVOICE_IMMUTABLE", "Редактировать можно только черновик счёта", 409
        )
    changes = payload.model_dump(exclude_unset=True, exclude={"items"})
    client_id = changes.get("client_id", invoice.client_id)
    deal_id = changes.get("deal_id", invoice.deal_id)
    # Check persisted context as well as the destination before any reassignment.
    validate_context(db, invoice.client_id, invoice.deal_id, actor)
    validate_context(db, client_id, deal_id, actor)
    if client_id != invoice.client_id:
        from app.modules.contracts.link_repository import has_invoice_links

        if has_invoice_links(db, invoice.id):
            raise DomainError(
                "CONTRACT_CLIENT_MISMATCH",
                "Нельзя сменить клиента счёта со связанными договорами",
                409,
            )
    old = snapshot(invoice)
    changed = {
        key: value for key, value in changes.items() if getattr(invoice, key) != value
    }
    items_changed = False
    if "items" in payload.model_fields_set:
        current = [
            dict(
                description=item.description,
                quantity=item.quantity,
                unit_price=item.unit_price,
            )
            for item in invoice.items
        ]
        items_changed = current != [item.model_dump() for item in payload.items]
    if items_changed:
        item_values, total = calculate(payload.items)
        # Flush orphan removals before reusing the unique per-invoice positions.
        invoice.items.clear()
        db.flush()
        invoice.items = [InvoiceItem(**item) for item in item_values]
        invoice.total = total
    for key, value in changed.items():
        setattr(invoice, key, value)
    if changed or items_changed:
        # A relationship-only update must also advance the invoice timestamp.
        from sqlalchemy import func

        invoice.updated_at = func.now()
        db.flush()
        repo.audit(
            db, actor, "invoice.updated", invoice, old=old, new=snapshot(invoice)
        )
    result = snapshot(invoice)
    from app.modules.invoices.workflow import decorate

    decorate(db, [invoice])
    result = response(invoice)
    db.commit()
    return result


def list_invoices(db, actor, page, page_size, client_id=None, deal_id=None, **filters):
    check_roles(actor, *Role)
    if client_id is not None:
        from app.modules.clients.service import get_client

        get_client(db, client_id, actor)
    if deal_id is not None:
        deals.get_deal(db, deal_id, actor)
    if (
        filters.get("date_from")
        and filters.get("date_to")
        and filters["date_from"] > filters["date_to"]
    ):
        raise DomainError("VALIDATION_ERROR", "Начало периода больше окончания", 422)
    if filters.get("status") == "overdue":
        from app.modules.invoices.workflow import business_zone, now

        zone = business_zone(db)
        filters["business_date"] = now().astimezone(zone).date()
    result = repo.list_invoices(
        db, actor, page, page_size, client_id, deal_id, **filters
    )
    from app.modules.invoices.workflow import decorate

    decorate(db, result["items"])
    return result


def preview(payload, actor):
    check_roles(actor, *Role)
    rows, total = calculate(payload.items)
    return dict(
        total=format(total, ".2f"),
        items=[
            dict(
                description=r["description"],
                quantity=format(r["quantity"], ".3f"),
                unit_price=format(r["unit_price"], ".2f"),
                line_total=format(r["line_total"], ".2f"),
                position=r["position"],
            )
            for r in rows
        ],
    )


def history(db, invoice_id, actor, page, page_size):
    get_invoice(db, invoice_id, actor)
    return repo.history(db, invoice_id, page, page_size)
