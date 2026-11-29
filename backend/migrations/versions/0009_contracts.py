"""Contract metadata; invoice links follow the invoices module."""
from alembic import op
import sqlalchemy as sa

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('contracts',
        sa.Column('id', sa.Uuid(), primary_key=True),
        sa.Column('document_id', sa.Uuid(), sa.ForeignKey('documents.id'), nullable=False, unique=True),
        sa.Column('contract_number', sa.String(100)),
        sa.Column('contract_date', sa.Date()),
        sa.Column('valid_until', sa.Date()),
        sa.Column('client_id', sa.Uuid(), sa.ForeignKey('clients.id'), nullable=False),
        sa.Column('deal_id', sa.Uuid(), sa.ForeignKey('deals.id')),
        sa.Column('created_by', sa.Uuid(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('archived_at', sa.DateTime(timezone=True)),
        sa.CheckConstraint('valid_until IS NULL OR contract_date IS NULL OR valid_until >= contract_date', name='validity_dates'),
        sa.CheckConstraint('contract_number IS NULL OR length(trim(contract_number)) > 0', name='number_not_blank'),
    )
    op.create_index('ix_contracts_client_created', 'contracts', ['client_id', 'created_at', 'id'])
    op.create_index('ix_contracts_deal_created', 'contracts', ['deal_id', 'created_at', 'id'])
    op.create_index('ix_contracts_created_by', 'contracts', ['created_by'])


def downgrade():
    op.drop_table('contracts')
