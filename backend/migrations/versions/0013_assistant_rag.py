"""Private derived text index for scoped document retrieval."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('assistant_document_indexes',
        sa.Column('document_id',sa.Uuid(),sa.ForeignKey('documents.id'),primary_key=True),
        sa.Column('status',sa.String(20),nullable=False),
        sa.Column('indexed_at',sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.Column('chunk_count',sa.Integer(),nullable=False),
        sa.CheckConstraint("status IN ('indexed','partial','empty','failed')",name='status'))
    op.create_table('assistant_document_chunks',
        sa.Column('id',sa.Uuid(),primary_key=True),
        sa.Column('document_id',sa.Uuid(),sa.ForeignKey('assistant_document_indexes.document_id'),nullable=False),
        sa.Column('position',sa.Integer(),nullable=False),sa.Column('locator',sa.String(200),nullable=False),
        sa.Column('content',sa.Text(),nullable=False),
        sa.Column('search_vector',postgresql.TSVECTOR(),sa.Computed("to_tsvector('russian'::regconfig, content)",persisted=True),nullable=False),
        sa.UniqueConstraint('document_id','position'))
    op.create_index('ix_assistant_document_chunks_document_id','assistant_document_chunks',['document_id'])
    op.create_index('ix_assistant_chunks_search','assistant_document_chunks',['search_vector'],postgresql_using='gin')


def downgrade():
    op.drop_table('assistant_document_chunks')
    op.drop_table('assistant_document_indexes')
