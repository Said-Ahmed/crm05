from datetime import date
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.shared.currencies import CurrencyCode
from app.modules.auth.dependencies import current_user
from app.modules.auth.router import verify_csrf
from app.modules.deals.router import pagination
from app.modules.invoices import service
from app.modules.invoices.schemas import (
    InvoiceCreate,
    InvoiceFromDeal,
    InvoiceUpdate,
    InvoiceResponse,
    InvoiceList,
    InvoiceCancel,
    InvoicePreview,
)

router = APIRouter(tags=["invoices"])


@router.post("/invoices/preview", dependencies=[Depends(verify_csrf)])
def preview(payload: InvoicePreview, actor=Depends(current_user)):
    return service.preview(payload, actor)


@router.post(
    "/invoices",
    status_code=201,
    response_model=InvoiceResponse,
    dependencies=[Depends(verify_csrf)],
)
def create(
    payload: InvoiceCreate, db: Session = Depends(get_db), actor=Depends(current_user)
):
    return service.create_invoice(db, payload, actor)


@router.post(
    "/invoices/from-deal/{deal_id}",
    status_code=201,
    response_model=InvoiceResponse,
    dependencies=[Depends(verify_csrf)],
)
def from_deal(
    deal_id: UUID,
    payload: InvoiceFromDeal,
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.create_invoice(db, payload, actor, from_deal=deal_id)


@router.get("/invoices", response_model=InvoiceList)
def invoices(
    client_id: UUID | None = None,
    deal_id: UUID | None = None,
    status: Literal["draft", "issued", "paid", "cancelled", "overdue"] | None = None,
    currency: CurrencyCode | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    paging=Depends(pagination),
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.list_invoices(
        db,
        actor,
        *paging,
        client_id=client_id,
        deal_id=deal_id,
        status=status,
        currency=currency,
        date_from=date_from,
        date_to=date_to,
    )


@router.get("/clients/{client_id}/invoices", response_model=InvoiceList)
def client_invoices(
    client_id: UUID,
    paging=Depends(pagination),
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.list_invoices(db, actor, *paging, client_id=client_id)


@router.get("/deals/{deal_id}/invoices", response_model=InvoiceList)
def deal_invoices(
    deal_id: UUID,
    paging=Depends(pagination),
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.list_invoices(db, actor, *paging, deal_id=deal_id)


@router.get("/invoices/{invoice_id}", response_model=InvoiceResponse)
def invoice(
    invoice_id: UUID, db: Session = Depends(get_db), actor=Depends(current_user)
):
    return service.get_invoice(db, invoice_id, actor)


@router.patch(
    "/invoices/{invoice_id}",
    response_model=InvoiceResponse,
    dependencies=[Depends(verify_csrf)],
)
def update(
    invoice_id: UUID,
    payload: InvoiceUpdate,
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.update_invoice(db, invoice_id, payload, actor)


from app.modules.invoices import workflow
from app.modules.documents.router import storage


@router.post(
    "/invoices/{invoice_id}/issue",
    response_model=InvoiceResponse,
    dependencies=[Depends(verify_csrf)],
)
def issue(
    invoice_id: UUID,
    db: Session = Depends(get_db),
    actor=Depends(current_user),
    adapter=Depends(storage),
):
    return workflow.issue(db, invoice_id, actor, adapter)


@router.post(
    "/invoices/{invoice_id}/mark-paid",
    response_model=InvoiceResponse,
    dependencies=[Depends(verify_csrf)],
)
def paid(invoice_id: UUID, db: Session = Depends(get_db), actor=Depends(current_user)):
    return workflow.transition(db, invoice_id, actor, "mark-paid")


@router.post(
    "/invoices/{invoice_id}/cancel",
    response_model=InvoiceResponse,
    dependencies=[Depends(verify_csrf)],
)
def cancel(
    invoice_id: UUID,
    payload: InvoiceCancel,
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return workflow.transition(db, invoice_id, actor, "cancel", payload.reason)


@router.get("/invoices/{invoice_id}/pdf")
def pdf(
    invoice_id: UUID,
    db: Session = Depends(get_db),
    actor=Depends(current_user),
    adapter=Depends(storage),
):
    document = workflow.pdf_document(db, invoice_id, actor)
    from app.modules.documents.router import download

    return download(document.id, db, actor, adapter)


@router.get("/invoices/{invoice_id}/history")
def history(
    invoice_id: UUID,
    paging=Depends(pagination),
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    return service.history(db, invoice_id, actor, *paging)
