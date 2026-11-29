from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.exceptions import ErrorResponse
from app.modules.auth.dependencies import current_user
from app.modules.auth.router import verify_csrf
from app.modules.assistant import schemas, service, rag
from app.modules.assistant.provider import provider

router = APIRouter(
    prefix="/assistant", tags=["assistant"], responses={502: {"model": ErrorResponse}}
)


@router.post("/ask", response_model=schemas.Answer, dependencies=[Depends(verify_csrf)])
def ask(
    payload: schemas.Ask,
    request: Request,
    db: Session = Depends(get_db),
    actor=Depends(current_user),
    llm=Depends(provider),
):
    return service.ask(db, actor, payload, llm, request.cookies.get("crm_session"))


@router.post(
    "/index", response_model=schemas.IndexResponse, dependencies=[Depends(verify_csrf)]
)
def index(
    payload: schemas.IndexRequest,
    db: Session = Depends(get_db),
    actor=Depends(current_user),
):
    with service.request_slot(actor.id):
        return rag.index_batch(db, actor, payload)
