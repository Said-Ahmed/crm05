"""Deal persistence, contact ownership, and company default currency."""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    settings = op.create_table(
        "company_settings",
        sa.Column("id", sa.SmallInteger(), primary_key=True),
        sa.Column("default_currency", sa.String(3), nullable=False, server_default="RUB"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("id = 1", name="company_settings_singleton"),
        sa.CheckConstraint("default_currency IN ('RUB', 'EUR', 'USD')", name="company_default_currency_supported"),
    )
    op.bulk_insert(settings, [{"id": 1, "default_currency": "RUB"}])
    # SQL default applies equally to ORM and direct INSERTs; no process-local cache.
    op.execute("""
        CREATE FUNCTION crm_default_currency() RETURNS varchar(3)
        LANGUAGE sql STABLE AS $$
          SELECT default_currency FROM company_settings WHERE id = 1
        $$
    """)
    op.create_unique_constraint("uq_contacts_id_client_id", "contacts", ["id", "client_id"])
    op.create_table(
        "deals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("title", sa.String(250), nullable=False),
        sa.Column("client_id", sa.Uuid(), sa.ForeignKey("clients.id"), nullable=False),
        sa.Column("contact_id", sa.Uuid()),
        sa.Column("owner_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("stage_id", sa.Uuid(), sa.ForeignKey("deal_stages.id"), nullable=False),
        sa.Column("amount", sa.Numeric(15, 2), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(3), nullable=False, server_default=sa.text("crm_default_currency()")),
        sa.Column("expected_close_date", sa.Date()),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.Column("lost_reason", sa.Text()),
        sa.Column("description", sa.Text()),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("archived_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("length(trim(title)) > 0", name="deal_title_not_blank"),
        sa.CheckConstraint("amount >= 0 AND amount <> 'NaN'::numeric", name="deal_amount_nonnegative"),
        sa.CheckConstraint("currency IN ('RUB', 'EUR', 'USD')", name="deal_currency_supported"),
        sa.ForeignKeyConstraint(["contact_id", "client_id"], ["contacts.id", "contacts.client_id"], name="fk_deals_contact_client_contacts"),
    )
    for field in ("client_id", "contact_id", "stage_id", "expected_close_date", "created_by", "created_at"):
        op.create_index(f"ix_deals_{field}", "deals", [field])
    op.create_index("ix_deals_owner_user_id_stage_id", "deals", ["owner_user_id", "stage_id"])
    # Lock the target stage until commit. A concurrent deactivation either sees
    # the committed new deal, or commits first and the assignment is rejected.
    op.execute("""
        CREATE FUNCTION crm_require_active_stage() RETURNS trigger
        LANGUAGE plpgsql AS $$
        DECLARE active boolean;
        BEGIN
          SELECT is_active INTO active FROM deal_stages WHERE id = NEW.stage_id FOR SHARE;
          IF FOUND AND NOT active THEN
            RAISE EXCEPTION 'Cannot assign an inactive deal stage'
              USING ERRCODE = '23514', CONSTRAINT = 'deal_stage_must_be_active';
          END IF;
          RETURN NEW;
        END
        $$
    """)
    op.execute("""
        CREATE TRIGGER deals_require_active_stage
        BEFORE INSERT OR UPDATE OF stage_id ON deals
        FOR EACH ROW EXECUTE FUNCTION crm_require_active_stage()
    """)


def downgrade():
    op.drop_table("deals")
    op.execute("DROP FUNCTION crm_require_active_stage()")
    op.drop_constraint("uq_contacts_id_client_id", "contacts", type_="unique")
    op.execute("DROP FUNCTION crm_default_currency()")
    op.drop_table("company_settings")
