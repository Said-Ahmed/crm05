from datetime import datetime, timezone
from sqlalchemy.exc import DBAPIError
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import logging
from app.core.exceptions import DomainError
from app.core.permissions import check_roles
from app.modules.users.models import Role
from app.modules.deals.service import begin_write
from app.modules.invoices import service, repository as repo
from app.modules.invoices.numbering import reserve_number
from app.modules.invoices.pdf import render_invoice
from app.modules.settings import repository as settings_repo
from app.modules.settings.schemas import CompanyResponse
from app.modules.documents.models import Document

logger = logging.getLogger("crm")
CLIENT_SNAPSHOT_FIELDS = (
    "client_type",
    "display_name",
    "company_name",
    "legal_name",
    "first_name",
    "last_name",
    "tax_id",
    "address",
    "city",
    "phone",
    "email",
)


def now():
    return datetime.now(timezone.utc)


def billing_settings(db, lock=False):
    row = settings_repo.company(db, lock)
    if (
        row is None
        or not row.company_name
        or not row.timezone
        or not row.invoice_prefix
    ):
        raise DomainError(
            "COMPANY_NOT_CONFIGURED",
            "Заполните название компании, часовой пояс и префикс счетов",
            409,
        )
    try:
        zone = ZoneInfo(row.timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise DomainError(
            "COMPANY_NOT_CONFIGURED", "Некорректный часовой пояс компании", 409
        ) from exc
    return row, zone


def business_zone(db):
    row = settings_repo.company(db)
    if row is None or not row.timezone:
        raise DomainError(
            "COMPANY_NOT_CONFIGURED", "Укажите часовой пояс компании", 409
        )
    try:
        return ZoneInfo(row.timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise DomainError(
            "COMPANY_NOT_CONFIGURED", "Некорректный часовой пояс компании", 409
        ) from exc


def decorate(db, rows):
    settings = settings_repo.company(db)
    needs_date = any(
        row.status == "issued" and row.due_date and not row.paid_at for row in rows
    )
    if needs_date:
        zone = business_zone(db)
        business_date = now().astimezone(zone).date()
    else:
        business_date = None
    for row in rows:
        row.overdue = bool(
            row.status == "issued"
            and row.due_date
            and not row.paid_at
            and business_date
            and row.due_date <= business_date
        )
        row.business_timezone = settings.timezone if settings else None
    return rows


def issue(db, invoice_id, actor, storage):
    begin_write(db, actor)
    check_roles(actor, Role.ADMIN, Role.MANAGER)
    invoice = service.get_invoice(db, invoice_id, actor, lock=True)
    if invoice.status != "draft":
        if (
            invoice.status in ("issued", "paid", "cancelled")
            and repo.pdf_document(db, invoice.id) is not None
        ):
            result = service.response(invoice)
            db.commit()
            return result
        raise DomainError(
            "INVOICE_STATE_CONFLICT", "Счёт уже не является черновиком", 409
        )
    service.validate_context(db, invoice.client_id, invoice.deal_id, actor)
    if not invoice.items:
        raise DomainError("INVOICE_EMPTY", "Добавьте хотя бы одну позицию", 422)
    settings, zone = billing_settings(db, True)
    # Client FOR SHARE was acquired by validate_context, preventing concurrent edits.
    customer = repo.billing_client(db, invoice.client_id)
    from app.modules.invoices.schemas import ItemCreate

    item_values, total = service.calculate(
        [
            ItemCreate(
                description=i.description, quantity=i.quantity, unit_price=i.unit_price
            )
            for i in invoice.items
        ]
    )
    old = service.snapshot(invoice)
    timestamp = now()
    invoice.issue_date = timestamp.astimezone(zone).date()
    invoice.invoice_number = reserve_number(
        db, settings.invoice_prefix, invoice.issue_date.year
    )
    invoice.total = total
    for item, values in zip(invoice.items, item_values):
        item.line_total = values["line_total"]
    invoice.billing_snapshot = {
        key: getattr(customer, key) for key in CLIENT_SNAPSHOT_FIELDS
    }
    invoice.company_snapshot = CompanyResponse.model_validate(settings).model_dump(
        mode="json", exclude={"id"}
    )
    invoice.issued_at = timestamp
    content = render_invoice(invoice)
    key = storage.put(content)
    commit_started = False
    try:
        document = Document(
            document_type="invoice",
            title=f"Счёт {invoice.invoice_number}",
            original_filename=f"{invoice.invoice_number}.pdf",
            storage_key=key,
            content_type="application/pdf",
            size_bytes=len(content),
            client_id=invoice.client_id,
            deal_id=invoice.deal_id,
            invoice_id=invoice.id,
            uploaded_by=actor.id,
        )
        db.add(document)
        invoice.status = "issued"
        db.flush()
        from app.modules.documents.repository import audit as document_audit
        from app.modules.documents.service import snapshot as document_snapshot

        document_audit(
            db, actor, "document.generated", document, new=document_snapshot(document)
        )
        repo.audit(
            db, actor, "invoice.issued", invoice, old=old, new=service.snapshot(invoice)
        )
        decorate(db, [invoice])
        result = service.response(invoice)
        commit_started = True
        db.commit()
    except BaseException as exc:
        db.rollback()
        if (
            commit_started
            and isinstance(exc, DBAPIError)
            and exc.connection_invalidated
        ):
            # COMMIT may already have reached PostgreSQL. Keep the immutable file
            # for idempotent retry/reconciliation rather than destroy a paid record's PDF.
            logger.error("invoice_commit_uncertain")
        else:
            try:
                storage.delete(key)
            except OSError:
                logger.error("document_cleanup_failed")
        raise
    return result


def transition(db, invoice_id, actor, action, reason=None):
    begin_write(db, actor)
    check_roles(actor, Role.ADMIN, Role.MANAGER)
    invoice = service.get_invoice(db, invoice_id, actor, lock=True)
    target = "paid" if action == "mark-paid" else "cancelled"
    if invoice.status == target:
        if target == "cancelled" and invoice.cancel_reason != reason:
            raise DomainError(
                "CANCEL_REASON_MISMATCH", "Счёт уже отменён с другой причиной", 409
            )
        result = service.response(invoice)
        db.commit()
        return result
    if invoice.status != "issued":
        raise DomainError(
            "INVOICE_STATE_CONFLICT",
            "Действие доступно только для выставленного счёта",
            409,
        )
    billing_settings(db)  # Never silently use browser/UTC date for a business event.
    old = service.snapshot(invoice)
    if target == "paid":
        invoice.paid_at = now()
    else:
        invoice.cancelled_at = now()
        invoice.cancel_reason = reason
    invoice.status = target
    db.flush()
    repo.audit(
        db,
        actor,
        "invoice.paid" if target == "paid" else "invoice.cancelled",
        invoice,
        old=old,
        new=service.snapshot(invoice),
    )
    decorate(db, [invoice])
    result = service.response(invoice)
    db.commit()
    return result


def pdf_document(db, invoice_id, actor):
    invoice = service.get_invoice(db, invoice_id, actor)
    if invoice.status == "draft":
        raise DomainError("INVOICE_NOT_ISSUED", "Счёт ещё не выставлен", 409)
    document = repo.pdf_document(db, invoice.id)
    if document is None:
        raise DomainError("STORAGE_UNAVAILABLE", "PDF временно недоступен", 503)
    return document
