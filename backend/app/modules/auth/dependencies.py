from fastapi import Depends, Request
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.exceptions import DomainError
from app.modules.auth.service import authenticate


def current_user(request: Request, db: Session = Depends(get_db)):
    return authenticate(db, request.cookies.get("crm_session"))[1]


def admin_user(user=Depends(current_user)):
    if user.role != "admin":
        raise DomainError("FORBIDDEN", "Нет прав", 403)
    return user
