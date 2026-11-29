from alembic import context
from sqlalchemy import create_engine, pool
from app.core.config import get_settings
from app.shared.models import Base
from app.modules.users.models import User
from app.modules.auth.models import UserSession
from app.modules.audit.models import AuditLog
from app.modules.clients.models import Client, Contact
from app.modules.deals.models import DealStage, Deal, DealStageHistory
from app.modules.settings.models import CompanySettings

from app.modules.documents.models import Document
from app.modules.contracts.models import Contract, ContractInvoiceLink
from app.modules.invoices.models import Invoice, InvoiceItem, InvoiceSequence

from app.modules.assistant.models import DocumentIndex, DocumentChunk

# Import module models here when introduced.
target_metadata = Base.metadata

if context.is_offline_mode():
    context.configure(
        url=str(get_settings().database_url),
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(
        str(get_settings().database_url),
        poolclass=pool.NullPool,
        connect_args={"options": "-c timezone=UTC"},
    )
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
