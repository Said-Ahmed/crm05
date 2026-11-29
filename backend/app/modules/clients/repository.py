from sqlalchemy import func, select, or_
from app.modules.audit.models import AuditLog
from app.modules.clients.models import Client
from app.modules.clients.duplicate_rules import normalize_duplicate_value


def get_client(db, client_id, lock=False):
    query = select(Client).where(Client.id == client_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    return db.scalar(query)


def list_clients(
    db,
    page,
    page_size,
    q=None,
    client_type=None,
    status=None,
    sort_by="created_at",
    sort_order="asc",
):
    conditions = []
    if q and q.strip():
        # Escape LIKE metacharacters: user input is a literal substring.
        term = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        conditions.append(
            or_(
                *(
                    column.ilike(f"%{term}%", escape="\\")
                    for column in (
                        Client.display_name,
                        Client.company_name,
                        Client.first_name,
                        Client.last_name,
                        func.concat_ws(" ", Client.first_name, Client.last_name),
                        Client.phone,
                        Client.email,
                        Client.tax_id,
                    )
                )
            )
        )
    if client_type:
        conditions.append(Client.client_type == client_type)
    if status:
        conditions.append(Client.status == status)
    # Explicit mapping also protects callers outside HTTP validation.
    columns = {
        column.name: column
        for column in (
            Client.created_at,
            Client.updated_at,
            Client.display_name,
            Client.client_type,
            Client.status,
            Client.company_name,
            Client.first_name,
            Client.last_name,
            Client.email,
            Client.phone,
            Client.tax_id,
            Client.city,
        )
    }
    column = columns[sort_by]
    order = column.desc() if sort_order == "desc" else column.asc()
    total = db.scalar(select(func.count()).select_from(Client).where(*conditions))
    items = db.scalars(
        select(Client)
        .where(*conditions)
        .order_by(order.nulls_last(), Client.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return items, total


def duplicate_matches(db, fields, exclude_client_id=None):
    expressions = []
    for name, value in fields.items():
        if value is None:
            continue
        column = getattr(Client, name)
        normalized = normalize_duplicate_value(name, value)
        if name == "phone":
            expression = func.regexp_replace(column, "[^0-9]", "", "g")
        elif name == "tax_id":
            expression = func.lower(func.regexp_replace(column, r"\s+", "", "g"))
        else:
            expression = func.lower(
                func.trim(func.regexp_replace(column, r"\s+", " ", "g"))
            )
        if normalized:
            expressions.append((name, expression == normalized))
    if not expressions:
        return {"items": [], "total": 0}
    conditions = [or_(*(expr for _, expr in expressions))]
    if exclude_client_id:
        conditions.append(Client.id != exclude_client_id)
    total = db.scalar(select(func.count()).select_from(Client).where(*conditions))
    rows = db.execute(
        select(
            Client.id,
            Client.display_name,
            *(expr.label(f"match_{name}") for name, expr in expressions),
        )
        .where(*conditions)
        .order_by(Client.created_at, Client.id)
        .limit(20)
    ).mappings()
    return {
        "total": total,
        "items": [
            {
                "id": row["id"],
                "display_name": row["display_name"],
                "matched_fields": [
                    name for name, _ in expressions if row[f"match_{name}"]
                ],
            }
            for row in rows
        ],
    }


def add_client(db, client):
    db.add(client)
    db.flush()


def add_audit(db, actor_id, action, client_id, old=None, new=None):
    db.add(
        AuditLog(
            user_id=actor_id,
            action=action,
            entity_type="client",
            entity_id=client_id,
            old_values=old,
            new_values=new,
        )
    )
