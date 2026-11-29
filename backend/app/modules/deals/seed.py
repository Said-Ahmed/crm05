"""Idempotent initial stage seed: python -m app.modules.deals.seed."""

from app.core.database import get_session_factory
from app.core.exceptions import DomainError
from app.modules.deals.stage_service import seed_initial_stages


def main():
    try:
        with get_session_factory()() as db:
            created = seed_initial_stages(db)
    except DomainError as exc:
        raise SystemExit(exc.message) from exc
    print(f"Создано начальных этапов: {created}")


if __name__ == "__main__":
    main()
