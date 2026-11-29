"""Deal stages and the five initial pipeline stages."""
from uuid import uuid4
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    stages = op.create_table(
        "deal_stages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("code", sa.String(50), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("is_won", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_lost", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("code ~ '^[a-z][a-z0-9_]{0,49}$'", name="stage_code"),
        sa.CheckConstraint("length(trim(name)) > 0", name="stage_name_not_blank"),
        sa.CheckConstraint("position > 0", name="stage_position_positive"),
        sa.CheckConstraint("NOT (is_won AND is_lost)", name="stage_terminal_exclusive"),
        sa.CheckConstraint("is_won = (code = 'won') AND is_lost = (code = 'lost')", name="stage_terminal_codes"),
        sa.CheckConstraint("is_system = (code IN ('new','negotiation','commercial_offer','won','lost'))", name="stage_system_codes"),
        sa.UniqueConstraint("position", name="uq_deal_stages_position", deferrable=True, initially="IMMEDIATE"),
    )
    op.create_index("uq_deal_stages_won", "deal_stages", ["is_won"], unique=True, postgresql_where=sa.text("is_won"))
    op.create_index("uq_deal_stages_lost", "deal_stages", ["is_lost"], unique=True, postgresql_where=sa.text("is_lost"))
    # Frozen migration data: do not import mutable application seed code.
    initial = [
        ("new", "Новая сделка"), ("negotiation", "Переговоры"),
        ("commercial_offer", "Коммерческое предложение"),
        ("won", "Успешно закрыта"), ("lost", "Проиграна"),
    ]
    op.bulk_insert(stages, [dict(id=uuid4(), code=code, name=name, position=position,
                                is_active=True, is_system=True, is_won=code == "won", is_lost=code == "lost")
                            for position, (code, name) in enumerate(initial, 1)])


def downgrade():
    op.drop_table("deal_stages")
