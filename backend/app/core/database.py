from collections.abc import Generator
from functools import lru_cache
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from app.core.config import get_settings


@lru_cache
def get_engine():
    return create_engine(
        str(get_settings().database_url),
        pool_pre_ping=True,
        connect_args={
            "options": "-c timezone=UTC -c statement_timeout=10000",
            "connect_timeout": 5,
        },
    )


@lru_cache
def get_session_factory():
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    # Services own transaction boundaries. Close rolls back unfinished work.
    with get_session_factory()() as session:
        yield session
