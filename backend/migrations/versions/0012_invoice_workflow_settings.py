"""Company billing configuration, immutable company snapshot and cancellation reason."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None


def upgrade():
    for name, datatype in [('company_name',sa.String(200)),('legal_name',sa.String(250)),
        ('tax_id',sa.String(100)),('address',sa.Text()),('phone',sa.String(50)),
        ('email',sa.String(320)),('timezone',sa.String(100)),('invoice_prefix',sa.String(30)),
        ('bank_details',JSONB())]:
        op.add_column('company_settings',sa.Column(name,datatype,nullable=True))
    op.add_column('invoices',sa.Column('company_snapshot',JSONB(),nullable=True))
    op.add_column('invoices',sa.Column('cancel_reason',sa.Text(),nullable=True))


def downgrade():
    op.drop_column('invoices','cancel_reason')
    op.drop_column('invoices','company_snapshot')
    for name in ['bank_details','invoice_prefix','timezone','email','phone','address','tax_id','legal_name','company_name']:
        op.drop_column('company_settings',name)
