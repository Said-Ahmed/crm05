from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from app.core.exceptions import DomainError
from app.modules.audit.models import AuditLog
from app.modules.deals.models import Deal, DealStage, DealStageHistory
from app.modules.deals.schemas import DealCreate, DealStageChange, DealUpdate
from app.modules.deals import service
from app.modules.deals.stage_service import set_active
from app.modules.users.models import User
from test_deal_concurrency import committed_deal_data


def parallel(jobs):
    barrier = Barrier(len(jobs))

    def run(job):
        barrier.wait(timeout=5)
        return job()

    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = [pool.submit(run, job) for job in jobs]
        return [f.result(timeout=20) for f in futures]


def create(db_engine, ids):
    with Session(db_engine) as db:
        row = service.create_deal(
            db,
            DealCreate(title="Concurrent", client_id=ids["client"]),
            db.get(User, ids["actor"]),
        )
        return row.id


def test_concurrent_different_transitions_form_a_single_chain(
    db_engine, committed_deal_data
):
    ids = committed_deal_data
    deal_id = create(db_engine, ids)
    with Session(db_engine) as db:
        targets = [
            s.id
            for s in db.scalars(
                select(DealStage).where(DealStage.code.in_(["won", "negotiation"]))
            )
        ]

    def transition(target):
        with Session(db_engine) as db:
            db.execute(text("SET LOCAL statement_timeout='15s'"))
            service.change_stage(
                db,
                deal_id,
                DealStageChange(stage_id=target),
                db.get(User, ids["actor"]),
            )

    parallel([lambda: transition(targets[0]), lambda: transition(targets[1])])
    with Session(db_engine) as db:
        history = db.scalars(
            select(DealStageHistory)
            .where(DealStageHistory.deal_id == deal_id)
            .order_by(DealStageHistory.changed_at, DealStageHistory.id)
        ).all()
        assert len(history) == 3
        assert history[0].previous_stage_id is None
        assert history[1].previous_stage_id == history[0].new_stage_id
        assert history[2].previous_stage_id == history[1].new_stage_id
        row = db.get(Deal, deal_id)
        assert row.stage_id == history[2].new_stage_id
        assert bool(row.closed_at) == (row.stage.code == "won")


def test_concurrent_same_transition_is_noop_once(db_engine, committed_deal_data):
    ids = committed_deal_data
    deal_id = create(db_engine, ids)
    with Session(db_engine) as db:
        target = db.scalar(select(DealStage.id).where(DealStage.code == "won"))

    def transition():
        with Session(db_engine) as db:
            service.change_stage(
                db,
                deal_id,
                DealStageChange(stage_id=target),
                db.get(User, ids["actor"]),
            )

    parallel([transition, transition])
    with Session(db_engine) as db:
        history = db.scalars(
            select(DealStageHistory).where(DealStageHistory.deal_id == deal_id)
        ).all()
        logs = db.scalars(
            select(AuditLog).where(
                AuditLog.entity_id == deal_id, AuditLog.action == "deal.stage_changed"
            )
        ).all()
        assert len(history) == 2 and len(logs) == 1


def test_service_creation_vs_deactivation_is_consistent(db_engine, committed_deal_data):
    ids = committed_deal_data

    def assign():
        try:
            create(db_engine, ids)
            return "created"
        except DomainError as exc:
            return exc.code

    def deactivate():
        with Session(db_engine) as db:
            try:
                set_active(db, db.get(User, ids["actor"]), ids["stage"], False)
                return "deactivated"
            except DomainError as exc:
                return exc.code

    result = parallel([assign, deactivate])
    assert result in (["created", "STAGE_IN_USE"], ["STAGE_INACTIVE", "deactivated"])
    with Session(db_engine) as db:
        deal = db.scalar(select(Deal).where(Deal.created_by == ids["actor"]))
        assert bool(deal) == db.get(DealStage, ids["stage"]).is_active


def test_write_rechecks_actor_after_waiting_for_user_lock(
    db_engine, committed_deal_data
):
    from queue import Queue
    from test_deal_concurrency import wait_for_block
    from app.modules.users.repository import serialize_user_writes

    ids = committed_deal_data
    deal_id = create(db_engine, ids)
    pids = Queue()

    def edit():
        with Session(db_engine) as db:
            actor = db.get(User, ids["actor"])
            db.execute(text("SET LOCAL statement_timeout='15s'"))
            pids.put(db.scalar(text("SELECT pg_backend_pid()")))
            try:
                service.update_deal(
                    db, deal_id, DealUpdate(title="Blocked edit"), actor
                )
            except DomainError as exc:
                return exc.code
            return "unexpected success"

    with Session(db_engine) as db, ThreadPoolExecutor(max_workers=1) as pool:
        serialize_user_writes(db)
        actor = db.get(User, ids["actor"])
        actor.is_active = False
        db.flush()
        future = pool.submit(edit)
        try:
            wait_for_block(db_engine, pids.get(timeout=5))
        finally:
            db.commit()
        assert future.result(timeout=20) == "UNAUTHORIZED"
    with Session(db_engine) as db:
        assert db.get(Deal, deal_id).title == "Concurrent"
