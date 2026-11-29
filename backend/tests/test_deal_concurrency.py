from concurrent.futures import ThreadPoolExecutor
from queue import Queue
from time import monotonic, sleep
from uuid import uuid4

import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.exceptions import DomainError
from app.modules.audit.models import AuditLog
from app.modules.clients.models import Client
from app.modules.deals.models import Deal, DealStage, DealStageHistory
from app.modules.deals.stage_service import set_active
from app.modules.users.models import User


@pytest.fixture
def committed_deal_data(db_engine):
    with Session(db_engine) as db:
        actor = User(
            email=f"{uuid4()}@example.com",
            full_name="Concurrent admin",
            role="admin",
            password_hash="test-only",
        )
        db.add(actor)
        db.flush()
        client = Client(
            client_type="company", display_name="Concurrent client", created_by=actor.id
        )
        db.add(client)
        db.flush()
        stage = db.scalar(select(DealStage).where(DealStage.code == "new"))
        ids = dict(actor=actor.id, client=client.id, stage=stage.id)
        db.commit()
    try:
        yield ids
    finally:
        with Session(db_engine) as db:
            db.execute(
                delete(DealStageHistory).where(
                    DealStageHistory.deal_id.in_(
                        select(Deal.id).where(Deal.created_by == ids["actor"])
                    )
                )
            )
            db.execute(delete(Deal).where(Deal.created_by == ids["actor"]))
            db.execute(delete(AuditLog).where(AuditLog.user_id == ids["actor"]))
            db.execute(delete(Client).where(Client.id == ids["client"]))
            db.execute(delete(User).where(User.id == ids["actor"]))
            db.get(DealStage, ids["stage"]).is_active = True
            db.commit()


def wait_for_block(db_engine, blocked_pid):
    deadline = monotonic() + 10
    while monotonic() < deadline:
        with db_engine.connect() as db:
            if db.scalar(
                text("SELECT cardinality(pg_blocking_pids(:pid)) > 0"),
                {"pid": blocked_pid},
            ):
                return
        sleep(0.01)
    pytest.fail("Expected a PostgreSQL lock wait")


def new_deal(ids):
    return Deal(
        title="Concurrent deal",
        client_id=ids["client"],
        stage_id=ids["stage"],
        owner_user_id=ids["actor"],
        created_by=ids["actor"],
    )


def test_assignment_commits_first_and_deactivation_counts_it(
    db_engine, committed_deal_data
):
    ids, pids = committed_deal_data, Queue()

    def deactivate():
        with Session(db_engine) as db:
            db.execute(text("SET LOCAL statement_timeout = '15s'"))
            pids.put(db.scalar(text("SELECT pg_backend_pid()")))
            try:
                set_active(db, db.get(User, ids["actor"]), ids["stage"], False)
            except DomainError as exc:
                return exc.code, exc.message
            return "unexpected success", ""

    with Session(db_engine) as db, ThreadPoolExecutor(max_workers=1) as pool:
        db.add(new_deal(ids))
        db.flush()
        future = pool.submit(deactivate)
        try:
            wait_for_block(db_engine, pids.get(timeout=5))
        finally:
            db.commit()
        code, message = future.result(timeout=20)
        assert code == "STAGE_IN_USE" and "1" in message
    with Session(db_engine) as db:
        assert db.get(DealStage, ids["stage"]).is_active
        assert db.scalar(select(Deal.id).where(Deal.created_by == ids["actor"]))


def test_deactivation_commits_first_and_assignment_is_rejected(
    db_engine, committed_deal_data
):
    ids, pids = committed_deal_data, Queue()

    def assign():
        with Session(db_engine) as db:
            db.execute(text("SET LOCAL statement_timeout = '15s'"))
            pids.put(db.scalar(text("SELECT pg_backend_pid()")))
            db.add(new_deal(ids))
            try:
                db.commit()
            except IntegrityError as exc:
                return exc.orig.diag.constraint_name
            return "unexpected success"

    with db_engine.connect() as connection, ThreadPoolExecutor(max_workers=1) as pool:
        transaction = connection.begin()
        # Service commits its savepoint, retaining row locks until outer commit.
        with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
            set_active(db, db.get(User, ids["actor"]), ids["stage"], False)
        future = pool.submit(assign)
        try:
            wait_for_block(db_engine, pids.get(timeout=5))
        finally:
            transaction.commit()
        assert future.result(timeout=20) == "deal_stage_must_be_active"
    with Session(db_engine) as db:
        assert not db.get(DealStage, ids["stage"]).is_active
        assert db.scalar(select(Deal.id).where(Deal.created_by == ids["actor"])) is None
