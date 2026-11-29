from types import SimpleNamespace
from uuid import uuid4

import pytest
from app.core.exceptions import DomainError
from app.core.permissions import check_roles, require_record_access
from app.modules.auth.dependencies import require_roles
from app.modules.users.models import Role


@pytest.mark.parametrize("role", list(Role))
@pytest.mark.parametrize("owner", ["own", "foreign", "none"])
def test_record_policy(role, owner):
    actor = SimpleNamespace(id=uuid4(), role=role, is_active=True)
    owner_id = actor.id if owner == "own" else uuid4() if owner == "foreign" else None
    if role == Role.SALES and owner != "own":
        with pytest.raises(DomainError) as exc:
            require_record_access(actor, owner_id)
        assert exc.value.status_code == 404
    else:
        require_record_access(actor, owner_id)


@pytest.mark.parametrize(
    "role,active,status", [("admin", False, 401), ("unknown", True, 403)]
)
def test_fail_closed(role, active, status):
    actor = SimpleNamespace(id=uuid4(), role=role, is_active=active)
    with pytest.raises(DomainError) as exc:
        require_record_access(actor, actor.id)
    assert exc.value.status_code == status


def test_empty_or_unknown_role_dependency_rejected():
    with pytest.raises(ValueError):
        require_roles()
    with pytest.raises(ValueError):
        require_roles("unknown")


@pytest.mark.parametrize("role", list(Role))
@pytest.mark.parametrize(
    "allowed", [(Role.ADMIN,), (Role.ADMIN, Role.MANAGER), tuple(Role)]
)
def test_role_matrix(role, allowed):
    actor = SimpleNamespace(id=uuid4(), role=role, is_active=True)
    if role in allowed:
        check_roles(actor, *allowed)
    else:
        with pytest.raises(DomainError) as exc:
            check_roles(actor, *allowed)
        assert exc.value.status_code == 403
