from sqlalchemy import func, select, text
from app.modules.audit.models import AuditLog
from app.modules.deals.models import DealStage, Deal


def serialize_changes(db):
    db.execute(text("SELECT pg_advisory_xact_lock(71093)"))


def all_stages(db, lock=False):
    query = select(DealStage).order_by(DealStage.position, DealStage.id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    return list(db.scalars(query))


def list_stages(db, page, page_size, include_inactive=False):
    conditions = [] if include_inactive else [DealStage.is_active.is_(True)]
    total = db.scalar(select(func.count()).select_from(DealStage).where(*conditions))
    items = db.scalars(
        select(DealStage)
        .where(*conditions)
        .order_by(DealStage.position, DealStage.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return dict(items=items, total=total, page=page, page_size=page_size)


def defer_positions(db):
    db.execute(text("SET CONSTRAINTS uq_deal_stages_position DEFERRED"))


def validate_positions(db):
    db.flush()
    db.execute(text("SET CONSTRAINTS uq_deal_stages_position IMMEDIATE"))


def audit(db, actor_id, action, stage_id, old=None, new=None):
    db.add(
        AuditLog(
            user_id=actor_id,
            action=action,
            entity_type="deal_stage",
            entity_id=stage_id,
            old_values=old,
            new_values=new,
        )
    )


def add_stage(db, stage):
    db.add(stage)
    db.flush()


def deal_count(db, stage_id):
    return db.scalar(
        select(func.count()).select_from(Deal).where(Deal.stage_id == stage_id)
    )
