from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4
import pytest
from sqlalchemy import select, delete
from sqlalchemy.orm import Session
from app.core.exceptions import DomainError
from app.modules.audit.models import AuditLog
from app.modules.deals.models import DealStage
from app.modules.deals.stage_service import (
    create_stage,
    reorder_stages,
    seed_initial_stages,
)
from app.modules.deals.stage_schemas import StageCreate, StageReorder
from app.modules.users.models import User


@pytest.fixture
def catalog(db_engine):
    # Committed fixtures are necessary for independent connections in real races.
    with Session(db_engine) as db:
        saved = [
            dict(row) for row in db.execute(select(DealStage.__table__)).mappings()
        ]
        actor = User(
            email=f"{uuid4()}@example.com",
            full_name="Concurrent admin",
            role="admin",
            password_hash="test-only",
        )
        db.add(actor)
        db.commit()
        actor_id = actor.id
    try:
        yield actor_id
    finally:
        with Session(db_engine) as db:
            db.execute(delete(AuditLog).where(AuditLog.entity_type == "deal_stage"))
            db.execute(delete(DealStage))
            db.execute(DealStage.__table__.insert(), saved)
            db.execute(delete(User).where(User.id == actor_id))
            db.commit()


def parallel(jobs):
    barrier = Barrier(len(jobs))

    def run(job):
        barrier.wait(timeout=10)
        return job()

    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = [pool.submit(run, job) for job in jobs]
        return [future.result(timeout=20) for future in futures]


def test_concurrent_creates_have_unique_contiguous_positions(db_engine, catalog):
    def job(code):
        with Session(db_engine) as db:
            actor = db.get(User, catalog)
            return create_stage(db, actor, StageCreate(code=code, name=code)).code

    assert set(parallel([lambda: job("stage_a"), lambda: job("stage_b")])) == {
        "stage_a",
        "stage_b",
    }
    with Session(db_engine) as db:
        rows = db.scalars(select(DealStage).order_by(DealStage.position)).all()
        assert [r.position for r in rows] == list(range(1, 8))
        assert [r.code for r in rows[-2:]] == ["won", "lost"]


def test_concurrent_duplicate_code_returns_domain_conflict(db_engine, catalog):
    def job():
        with Session(db_engine) as db:
            try:
                create_stage(
                    db,
                    db.get(User, catalog),
                    StageCreate(code="duplicate", name="Duplicate"),
                )
                return "created"
            except DomainError as exc:
                return exc.code

    assert sorted(parallel([job, job])) == ["STAGE_CODE_EXISTS", "created"]


def test_create_vs_reorder_never_loses_a_stage(db_engine, catalog):
    with Session(db_engine) as db:
        order = [
            r.id
            for r in db.scalars(
                select(DealStage)
                .where(~DealStage.is_won, ~DealStage.is_lost)
                .order_by(DealStage.position.desc())
            )
        ]

    def create():
        with Session(db_engine) as db:
            create_stage(
                db,
                db.get(User, catalog),
                StageCreate(code="concurrent", name="Concurrent"),
            )
            return "created"

    def reorder():
        with Session(db_engine) as db:
            try:
                reorder_stages(db, db.get(User, catalog), StageReorder(stage_ids=order))
                return "reordered"
            except DomainError as exc:
                return exc.code

    results = parallel([create, reorder])
    assert results[0] == "created" and results[1] in (
        "reordered",
        "STAGE_ORDER_CONFLICT",
    )
    with Session(db_engine) as db:
        rows = db.scalars(select(DealStage).order_by(DealStage.position)).all()
        assert len(rows) == 6 and [r.position for r in rows] == list(range(1, 7))
        assert [r.code for r in rows[-2:]] == ["won", "lost"]


def test_concurrent_seed_initializes_only_once(db_engine, catalog):
    with Session(db_engine) as db:
        db.execute(delete(DealStage))
        db.commit()

    def seed():
        with Session(db_engine) as db:
            return seed_initial_stages(db)

    assert sorted(parallel([seed, seed])) == [0, 5]
    with Session(db_engine) as db:
        assert len(db.scalars(select(DealStage)).all()) == 5
