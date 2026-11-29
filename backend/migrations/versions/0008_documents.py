"""Private document metadata; invoice FK follows the invoices table."""
from alembic import op
import sqlalchemy as sa

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('documents',
        sa.Column('id', sa.Uuid(), primary_key=True),
        sa.Column('document_type', sa.String(30), nullable=False),
        sa.Column('title', sa.String(250), nullable=False),
        sa.Column('original_filename', sa.String(255), nullable=False),
        sa.Column('storage_key', sa.Text(), nullable=False, unique=True),
        sa.Column('content_type', sa.String(150), nullable=False),
        sa.Column('size_bytes', sa.BigInteger(), nullable=False),
        sa.Column('client_id', sa.Uuid(), sa.ForeignKey('clients.id')),
        sa.Column('deal_id', sa.Uuid(), sa.ForeignKey('deals.id')),
        sa.Column('invoice_id', sa.Uuid(), unique=True),
        sa.Column('uploaded_by', sa.Uuid(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('archived_at', sa.DateTime(timezone=True)),
        sa.CheckConstraint("document_type IN ('contract', 'invoice', 'commercial_offer')", name='document_type'),
        sa.CheckConstraint('length(trim(title)) > 0', name='title_not_blank'),
        sa.CheckConstraint('size_bytes >= 0', name='size_nonnegative'),
        sa.CheckConstraint('client_id IS NOT NULL OR deal_id IS NOT NULL', name='context_required'),
    )
    op.create_index('ix_documents_client_created', 'documents', ['client_id', 'created_at', 'id'])
    op.create_index('ix_documents_deal_created', 'documents', ['deal_id', 'created_at', 'id'])
    op.create_index('ix_documents_uploaded_by', 'documents', ['uploaded_by'])


def downgrade():
    op.drop_table('documents')
