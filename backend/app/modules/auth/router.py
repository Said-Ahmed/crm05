import hmac
import secrets
import time
from collections import OrderedDict
from threading import Lock

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import DomainError
from app.core.security import csrf_token
from app.modules.auth import service
from app.modules.auth.schemas import CsrfResponse, LoginRequest, SessionResponse
from app.modules.auth.schemas import ChangePasswordRequest
from app.modules.auth.dependencies import current_user
from app.modules.users.schemas import UserResponse

SESSION_COOKIE = "crm_session"
CSRF_COOKIE = "crm_csrf_binding"
router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me", response_model=UserResponse)
def me(user=Depends(current_user)):
    return user


class LoginLimiter:
    # Single-process limiter; bounded memory and fixed 60-second windows.
    def __init__(self):
        self.entries = OrderedDict()
        self.lock = Lock()

    def check(self, key):
        with self.lock:
            current = time.monotonic()
            start, count = self.entries.get(key, (current, 0))
            if current - start >= 60:
                start, count = current, 0
            self.entries[key] = (start, count + 1)
            self.entries.move_to_end(key)
            if len(self.entries) > 10000:
                self.entries.popitem(last=False)
            if count >= 10:
                raise DomainError("RATE_LIMITED", "Слишком много попыток входа", 429)


limiter = LoginLimiter()


def verify_csrf(request: Request, settings: Settings = Depends(get_settings)):
    origin = request.headers.get("origin")
    if origin and origin != settings.frontend_origin:
        raise DomainError("CSRF_FAILED", "Проверка CSRF не пройдена", 403)
    binding = request.cookies.get(SESSION_COOKIE) or request.cookies.get(CSRF_COOKIE)
    supplied = request.headers.get("x-csrf-token", "")
    if (
        not binding
        or len(binding) > 256
        or len(supplied) > 256
        or not hmac.compare_digest(
            supplied.encode(),
            csrf_token(binding, settings.app_secret_key.get_secret_value()).encode(),
        )
    ):
        raise DomainError("CSRF_FAILED", "Проверка CSRF не пройдена", 403)


def set_session(response, token, settings):
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
        max_age=settings.session_ttl_minutes * 60,
    )


@router.post("/change-password", status_code=204, dependencies=[Depends(verify_csrf)])
def change_password(
    payload: ChangePasswordRequest,
    response: Response,
    db: Session = Depends(get_db),
    user=Depends(current_user),
    settings: Settings = Depends(get_settings),
):
    service.change_password(
        db,
        user,
        payload.current_password.get_secret_value(),
        payload.new_password.get_secret_value(),
    )
    for name in (SESSION_COOKIE, CSRF_COOKIE):
        response.delete_cookie(
            name, path="/", secure=settings.cookie_secure, httponly=True, samesite="lax"
        )


@router.post("/csrf", response_model=CsrfResponse)
def csrf(
    request: Request, response: Response, settings: Settings = Depends(get_settings)
):
    if request.headers.get("origin") not in (None, settings.frontend_origin):
        raise DomainError("CSRF_FAILED", "Проверка CSRF не пройдена", 403)
    binding = request.cookies.get(SESSION_COOKIE)
    if not binding:
        binding = secrets.token_urlsafe(32)
        response.set_cookie(
            CSRF_COOKIE,
            binding,
            httponly=True,
            secure=settings.cookie_secure,
            samesite="lax",
            path="/",
            max_age=600,
        )
    return CsrfResponse(
        csrf_token=csrf_token(binding, settings.app_secret_key.get_secret_value())
    )


@router.post(
    "/login", response_model=SessionResponse, dependencies=[Depends(verify_csrf)]
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    limiter.check(request.client.host if request.client else "unknown")
    token, session = service.login(
        db,
        str(payload.email),
        payload.password.get_secret_value(),
        settings,
        request.cookies.get(SESSION_COOKIE),
    )
    set_session(response, token, settings)
    return SessionResponse(expires_at=session.expires_at)


@router.post(
    "/refresh", response_model=SessionResponse, dependencies=[Depends(verify_csrf)]
)
def refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    token, session = service.refresh(db, request.cookies.get(SESSION_COOKIE), settings)
    set_session(response, token, settings)
    return SessionResponse(expires_at=session.expires_at)


@router.post("/logout", status_code=204, dependencies=[Depends(verify_csrf)])
def logout(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    service.logout(db, request.cookies.get(SESSION_COOKIE))
    response = Response(status_code=204)
    for name in (SESSION_COOKIE, CSRF_COOKIE):
        response.delete_cookie(
            name, path="/", secure=settings.cookie_secure, httponly=True, samesite="lax"
        )
    return response
