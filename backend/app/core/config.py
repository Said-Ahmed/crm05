from functools import lru_cache
from typing import Literal
from pydantic import (
    PostgresDsn,
    SecretStr,
    PositiveInt,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")
    groq_api_key: SecretStr | None = None
    groq_model: str = "openai/gpt-oss-120b"
    groq_timeout_seconds: PositiveInt = 60
    app_env: Literal["development", "test", "production"] = "development"
    app_secret_key: SecretStr
    database_url: PostgresDsn
    frontend_origin: str = "http://localhost:5173"
    cookie_secure: bool = False
    session_ttl_minutes: PositiveInt = 480
    company_timezone: str = "Europe/Moscow"
    default_currency: str = "RUB"
    file_storage_backend: Literal["local", "s3"] = "local"
    local_storage_path: str = "./storage"
    max_upload_size_bytes: PositiveInt = 10485760
    max_page_size: PositiveInt = 100
    client_transfer_max_rows: PositiveInt = 1000

    @model_validator(mode="after")
    def production_cookies(self):
        if self.app_env == "production" and not self.cookie_secure:
            raise ValueError("COOKIE_SECURE must be true in production")
        return self

    @field_validator("database_url")
    @classmethod
    def require_psycopg(cls, value):
        if value.scheme != "postgresql+psycopg":
            raise ValueError("Use postgresql+psycopg")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
