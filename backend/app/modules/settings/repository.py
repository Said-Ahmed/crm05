from sqlalchemy import select
from app.modules.settings.models import CompanySettings
from app.modules.audit.models import AuditLog


def company(db, lock=False):
    query = select(CompanySettings).where(CompanySettings.id == 1)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    return db.scalar(query)


def audit(db, actor, old, new):
    db.add(
        AuditLog(
            user_id=actor.id,
            action="company_settings.updated",
            entity_type="company_settings",
            old_values=old,
            new_values=new,
        )
    )
