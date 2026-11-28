"""Clients and contacts."""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def timestamps():
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("archived_at", sa.DateTime(timezone=True)),
    ]


def upgrade():
    op.create_table(
        "clients",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("client_type", sa.String(20), nullable=False),
        sa.Column("display_name", sa.String(250), nullable=False),
        sa.Column("company_name", sa.String(250)),
        sa.Column("first_name", sa.String(120)),
        sa.Column("last_name", sa.String(120)),
        sa.Column("legal_name", sa.String(250)),
        sa.Column("tax_id", sa.String(100)),
        sa.Column("phone", sa.String(50)),
        sa.Column("email", sa.String(320)),
        sa.Column("city", sa.String(120)),
        sa.Column("address", sa.Text()),
        sa.Column("status", sa.String(20), nullable=False, server_default="potential"),
        sa.Column("notes", sa.Text()),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        *timestamps(),
        sa.CheckConstraint("client_type IN ('company', 'individual')", name="client_type"),
        sa.CheckConstraint("length(trim(display_name)) > 0", name="display_name_not_blank"),
        sa.CheckConstraint("status IN ('potential','active','regular','inactive','archived')", name="status"),
        sa.CheckConstraint("(status = 'archived') = (archived_at IS NOT NULL)", name="archive_state"),
    )
    for field in ("client_type", "display_name", "tax_id", "phone", "email", "status", "created_by"):
        op.create_index(f"ix_clients_{field}", "clients", [field])
    op.create_table(
        "contacts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("client_id", sa.Uuid(), sa.ForeignKey("clients.id")),
        sa.Column("first_name", sa.String(120), nullable=False),
        sa.Column("last_name", sa.String(120)),
        sa.Column("position", sa.String(150)),
        sa.Column("phone", sa.String(50)),
        sa.Column("email", sa.String(320)),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()),
        *timestamps(),
        sa.CheckConstraint("length(trim(first_name)) > 0", name="first_name_not_blank"),
    )
    op.create_index("ix_contacts_client_id", "contacts", ["client_id"])
    op.create_index("uq_contacts_active_primary", "contacts", ["client_id"],
                    unique=True, postgresql_where=sa.text("is_primary AND archived_at IS NULL"))


def downgrade():
    op.drop_table("contacts")
    op.drop_table("clients")
