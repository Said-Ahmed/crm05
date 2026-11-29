from app.core.permissions import check_roles
from app.modules.users.models import Role
from app.shared.currencies import CURRENCIES


def list_currencies(actor, page, page_size):
    check_roles(actor, *Role)
    offset = (page - 1) * page_size
    return dict(
        items=CURRENCIES[offset : offset + page_size],
        total=len(CURRENCIES),
        page=page,
        page_size=page_size,
    )
