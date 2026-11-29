"""Many-to-many contract/invoice associations; deleting a link keeps both records."""
from alembic import op
import sqlalchemy as sa

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('contract_invoice_links',
        sa.Column('id',sa.Uuid(),primary_key=True),
        sa.Column('contract_id',sa.Uuid(),sa.ForeignKey('contracts.id'),nullable=False),
        sa.Column('invoice_id',sa.Uuid(),sa.ForeignKey('invoices.id'),nullable=False),
        sa.Column('created_by',sa.Uuid(),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.UniqueConstraint('contract_id','invoice_id',name='uq_contract_invoice_links_contract_invoice'))
    op.create_index('ix_contract_invoice_links_invoice_id','contract_invoice_links',['invoice_id'])
    op.create_index('ix_contract_invoice_links_created_by','contract_invoice_links',['created_by'])


def downgrade():
    op.drop_table('contract_invoice_links')
