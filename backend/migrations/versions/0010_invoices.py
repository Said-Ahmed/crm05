"""Invoices, draft items and number-sequence storage."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('invoices',
        sa.Column('id', sa.Uuid(), primary_key=True),
        sa.Column('invoice_number', sa.String(80), unique=True),
        sa.Column('client_id', sa.Uuid(), sa.ForeignKey('clients.id'), nullable=False),
        sa.Column('deal_id', sa.Uuid(), sa.ForeignKey('deals.id')),
        sa.Column('status', sa.String(20), nullable=False, server_default='draft'),
        sa.Column('issue_date', sa.Date()), sa.Column('due_date', sa.Date()),
        sa.Column('paid_at', sa.DateTime(timezone=True)),
        sa.Column('currency', sa.String(3), nullable=False, server_default=sa.text('crm_default_currency()')),
        sa.Column('total', sa.Numeric(15,2), nullable=False, server_default='0'),
        sa.Column('notes', sa.Text()), sa.Column('billing_snapshot', postgresql.JSONB()),
        sa.Column('created_by', sa.Uuid(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('issued_at', sa.DateTime(timezone=True)), sa.Column('cancelled_at', sa.DateTime(timezone=True)),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('draft','issued','paid','cancelled')", name='status'),
        sa.CheckConstraint("status = 'draft' OR invoice_number IS NOT NULL", name='number_required'),
        sa.CheckConstraint("currency IN ('RUB','EUR','USD')", name='currency_supported'),
        sa.CheckConstraint("total >= 0 AND total <> 'NaN'::numeric", name='total_nonnegative'))
    op.create_index('ix_invoices_client_created','invoices',['client_id','created_at','id'])
    op.create_index('ix_invoices_deal_created','invoices',['deal_id','created_at','id'])
    op.create_index('ix_invoices_created_by','invoices',['created_by'])
    op.create_table('invoice_items',
        sa.Column('id',sa.Uuid(),primary_key=True),
        sa.Column('invoice_id',sa.Uuid(),sa.ForeignKey('invoices.id'),nullable=False),
        sa.Column('description',sa.String(500),nullable=False),
        sa.Column('quantity',sa.Numeric(15,3),nullable=False),
        sa.Column('unit_price',sa.Numeric(15,2),nullable=False),
        sa.Column('line_total',sa.Numeric(15,2),nullable=False),
        sa.Column('position',sa.Integer(),nullable=False,server_default='0'),
        sa.CheckConstraint('length(trim(description)) > 0',name='description_not_blank'),
        sa.CheckConstraint("quantity > 0 AND quantity <> 'NaN'::numeric",name='quantity_positive'),
        sa.CheckConstraint("unit_price >= 0 AND unit_price <> 'NaN'::numeric",name='price_nonnegative'),
        sa.CheckConstraint("line_total >= 0 AND line_total <> 'NaN'::numeric",name='total_nonnegative'),
        sa.CheckConstraint('position >= 0',name='position_nonnegative'),
        sa.UniqueConstraint('invoice_id','position',name='uq_invoice_items_invoice_position'))
    op.create_table('invoice_sequences',
        sa.Column('id',sa.Uuid(),primary_key=True),sa.Column('prefix',sa.String(30),nullable=False),
        sa.Column('year',sa.SmallInteger(),nullable=False),
        sa.Column('current_value',sa.BigInteger(),nullable=False,server_default='0'),
        sa.Column('updated_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.UniqueConstraint('prefix','year',name='uq_invoice_sequences_prefix_year'),
        sa.CheckConstraint('length(trim(prefix)) > 0',name='prefix_not_blank'),
        sa.CheckConstraint('year BETWEEN 1 AND 9999',name='year_range'),
        sa.CheckConstraint('current_value >= 0',name='value_nonnegative'))
    op.create_foreign_key('fk_documents_invoice_id_invoices','documents','invoices',['invoice_id'],['id'])


def downgrade():
    op.drop_constraint('fk_documents_invoice_id_invoices','documents',type_='foreignkey')
    op.drop_table('invoice_sequences'); op.drop_table('invoice_items'); op.drop_table('invoices')
