from app.core.exceptions import DomainError
from app.core.permissions import check_roles
from app.modules.users.models import Role
from app.modules.deals.service import begin_write
from app.modules.settings import repository as repo
from app.modules.settings.schemas import CompanyResponse


def get_company(db, actor):
    check_roles(actor, Role.ADMIN)
    row = repo.company(db)
    if row is None:
        raise DomainError("SETTINGS_UNAVAILABLE", "Настройки компании недоступны", 503)
    return row


def update_company(db, payload, actor):
    begin_write(db, actor)
    check_roles(actor, Role.ADMIN)
    row = repo.company(db, True)
    if row is None:
        raise DomainError("SETTINGS_UNAVAILABLE", "Настройки компании недоступны", 503)
    values = payload.model_dump(exclude_unset=True, mode="json")
    if any(
        name in values and values[name] is None
        for name in ("company_name", "timezone", "invoice_prefix")
    ):
        raise DomainError(
            "VALIDATION_ERROR", "Обязательные настройки нельзя очищать", 422
        )
    old = CompanyResponse.model_validate(row).model_dump(mode="json")
    changes = {
        k: v
        for k, v in payload.model_dump(exclude_unset=True, mode="json").items()
        if getattr(row, k) != v
    }
    for k, v in changes.items():
        setattr(row, k, v)
    db.flush()
    new = CompanyResponse.model_validate(row).model_dump(mode="json")
    if changes:
        repo.audit(db, actor, old, new)
    db.commit()
    return new
