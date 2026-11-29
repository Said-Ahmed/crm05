from fastapi import Depends, Request
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.permissions import check_roles
from app.modules.auth.service import authenticate
from app.modules.users.models import Role


def current_user(request: Request, db: Session = Depends(get_db)):
    user = authenticate(db, request.cookies.get("crm_session"))[1]
    check_roles(user, *Role)
    return user


def require_roles(*roles: Role):
    if not roles or any(role not in tuple(Role) for role in roles):
        raise ValueError("Specify at least one supported role")

    def dependency(user=Depends(current_user)):
        check_roles(user, *roles)
        return user

    return dependency


admin_user = require_roles(Role.ADMIN)
