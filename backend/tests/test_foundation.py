import pytest
from pydantic import ValidationError
from app.core.config import Settings
from app.shared.models import Base, UUIDMixin, TimestampMixin, ArchiveMixin


def test_settings_validation():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_secret_key="test", database_url="sqlite:///test")
    settings = Settings(
        _env_file=None,
        app_secret_key="test",
        database_url="postgresql+psycopg://test:test@localhost/test",
    )
    assert (
        settings.model_dump()["app_secret_key"].__repr__() == "SecretStr('**********')"
    )


def test_mixins():
    class Example(UUIDMixin, TimestampMixin, ArchiveMixin, Base):
        __tablename__ = "foundation_example"

    assert Example.__table__.c.id.primary_key
    assert Example.__table__.c.created_at.type.timezone
    assert Example.__table__.c.archived_at.nullable
