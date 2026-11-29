from app.core.exceptions import DomainError
from app.core.permissions import check_roles
from app.modules.deals.models import DealStage
from app.modules.deals.stage_schemas import StageResponse
from app.modules.deals import stage_repository as repo
from app.modules.users.models import Role
from app.modules.users.repository import serialize_user_writes

INITIAL_STAGES = (
    ("new", "Новая сделка"),
    ("negotiation", "Переговоры"),
    ("commercial_offer", "Коммерческое предложение"),
    ("won", "Успешно закрыта"),
    ("lost", "Проиграна"),
)
SYSTEM_CODES = frozenset(code for code, _ in INITIAL_STAGES)


def snapshot(stage):
    return StageResponse.model_validate(stage).model_dump(mode="json")


def admin_write(db, actor):
    check_roles(actor, Role.ADMIN)
    # Same lock as role/status changes: recheck the principal before mutation.
    serialize_user_writes(db)
    db.refresh(actor)
    check_roles(actor, Role.ADMIN)
    repo.serialize_changes(db)
    return repo.all_stages(db, lock=True)


def find_stage(stages, stage_id):
    for stage in stages:
        if stage.id == stage_id:
            return stage
    raise DomainError("NOT_FOUND", "Этап не найден", 404)


def ordered(stages):
    normals = [stage for stage in stages if not stage.is_won and not stage.is_lost]
    terminals = sorted(
        (stage for stage in stages if stage.is_won or stage.is_lost),
        key=lambda stage: stage.is_lost,
    )
    return normals + terminals


def assign_positions(db, stages, actor_id, new_stage=None):
    for position, stage in enumerate(stages, 1):
        if stage.position != position:
            old = snapshot(stage)
            stage.position = position
            db.flush()
            if stage is not new_stage:
                repo.audit(
                    db, actor_id, "deal_stage.reordered", stage.id, old, snapshot(stage)
                )
    repo.validate_positions(db)


def list_stages(db, actor, page, page_size, include_inactive=False):
    check_roles(actor, *Role)
    if include_inactive:
        check_roles(actor, Role.ADMIN)
    return repo.list_stages(db, page, page_size, include_inactive)


def create_stage(db, actor, payload):
    stages = admin_write(db, actor)
    if payload.code in SYSTEM_CODES:
        raise DomainError(
            "STAGE_CODE_RESERVED", "Код зарезервирован для системного этапа", 409
        )
    if any(stage.code == payload.code for stage in stages):
        raise DomainError("STAGE_CODE_EXISTS", "Код этапа уже используется", 409)
    repo.defer_positions(db)
    stage = DealStage(code=payload.code, name=payload.name, position=len(stages) + 1)
    repo.add_stage(db, stage)
    assign_positions(db, ordered(stages + [stage]), actor.id, new_stage=stage)
    repo.audit(db, actor.id, "deal_stage.created", stage.id, new=snapshot(stage))
    db.commit()
    return stage


def rename_stage(db, actor, stage_id, payload):
    stage = find_stage(admin_write(db, actor), stage_id)
    if stage.name != payload.name:
        old = snapshot(stage)
        stage.name = payload.name
        db.flush()
        repo.audit(db, actor.id, "deal_stage.updated", stage.id, old, snapshot(stage))
    db.commit()
    return stage


def reorder_stages(db, actor, payload):
    stages = admin_write(db, actor)
    normals = {
        stage.id: stage for stage in stages if not stage.is_won and not stage.is_lost
    }
    if set(payload.stage_ids) != set(normals):
        raise DomainError(
            "STAGE_ORDER_CONFLICT",
            "Передайте все обычные этапы, включая неактивные, без конечных этапов",
            409,
        )
    repo.defer_positions(db)
    result = ordered(
        [normals[id] for id in payload.stage_ids]
        + [stage for stage in stages if stage.is_won or stage.is_lost]
    )
    assign_positions(db, result, actor.id)
    db.commit()
    return result


def set_active(db, actor, stage_id, active):
    stage = find_stage(admin_write(db, actor), stage_id)
    if not active:
        count = repo.deal_count(db, stage_id)
        if count:
            raise DomainError(
                "STAGE_IN_USE",
                f"Этап используется в сделках: {count}. Перенесите их на другой активный этап",
                409,
            )
    if stage.is_active != active:
        old = snapshot(stage)
        stage.is_active = active
        db.flush()
        repo.audit(
            db,
            actor.id,
            "deal_stage.activated" if active else "deal_stage.deactivated",
            stage.id,
            old,
            snapshot(stage),
        )
    db.commit()
    return stage


def seed_initial_stages(db):
    repo.serialize_changes(db)
    stages = repo.all_stages(db, lock=True)
    if stages:
        existing = {stage.code: stage for stage in stages}
        if not SYSTEM_CODES <= existing.keys() or any(
            not existing[code].is_system
            or existing[code].is_won != (code == "won")
            or existing[code].is_lost != (code == "lost")
            for code in SYSTEM_CODES
        ):
            raise DomainError(
                "STAGE_SEED_CONFLICT",
                "Справочник этапов заполнен частично или повреждён; требуется проверка администратора",
                409,
            )
        db.commit()
        return 0
    for position, (code, name) in enumerate(INITIAL_STAGES, 1):
        stage = DealStage(
            code=code,
            name=name,
            position=position,
            is_system=True,
            is_won=code == "won",
            is_lost=code == "lost",
        )
        repo.add_stage(db, stage)
        repo.audit(db, None, "deal_stage.seeded", stage.id, new=snapshot(stage))
    db.commit()
    return 5
