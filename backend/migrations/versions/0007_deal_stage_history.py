"""Immutable-through-API deal stage history."""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "deal_stage_history",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("deal_id", sa.Uuid(), sa.ForeignKey("deals.id"), nullable=False),
        sa.Column("previous_stage_id", sa.Uuid(), sa.ForeignKey("deal_stages.id")),
        sa.Column("new_stage_id", sa.Uuid(), sa.ForeignKey("deal_stages.id"), nullable=False),
        sa.Column("changed_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("reason", sa.Text()),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_deal_stage_history_deal_changed", "deal_stage_history", ["deal_id", "changed_at", "id"])
    op.create_index("ix_deal_stage_history_changed_by", "deal_stage_history", ["changed_by"])


def downgrade():
    op.drop_table("deal_stage_history")
