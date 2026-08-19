from __future__ import annotations

import re
from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    AI FrontDesk application settings.

    Configuration is loaded from environment variables and .env.

    Production principle:
        Secrets and infrastructure configuration must come from
        environment variables, not source code.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    # ==========================================================
    # Application
    # ==========================================================

    APP_NAME: str = "AI FrontDesk"

    APP_ENV: Literal[
        "development",
        "testing",
        "staging",
        "production",
    ] = "development"

    DEBUG: bool = False

    SECRET_KEY: str = Field(
        default="",
        min_length=32,
    )

    HOST: str = "0.0.0.0"
    PORT: int = 8000

    API_V1_PREFIX: str = "/api/v1"

    # ==========================================================
    # Database
    # ==========================================================

    DATABASE_URL: str = (
        "sqlite+aiosqlite:///./receptionist.db"
    )

    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 1800

    # ==========================================================
    # Redis
    # ==========================================================

    REDIS_URL: str = "redis://localhost:6379/0"

    REDIS_SOCKET_CONNECT_TIMEOUT: int = 5
    REDIS_SOCKET_TIMEOUT: int = 5

    REDIS_DEFAULT_TTL: int = 3600

    # ==========================================================
    # Celery
    # ==========================================================

    CELERY_BROKER_URL: str = ""
    CELERY_RESULT_BACKEND: str = ""

    # ==========================================================
    # CORS
    # ==========================================================

    ALLOWED_ORIGINS: str = ""

    # ==========================================================
    # Twilio
    # ==========================================================

    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_PHONE_NUMBER: str = ""

    # Public HTTPS URL used by Twilio webhooks.
    #
    # Example:
    # https://abc123.ngrok-free.app
    #
    PUBLIC_URL: str = ""

    TWILIO_VALIDATE_SIGNATURE: bool = True

    # ==========================================================
    # Gemini
    # ==========================================================

    GEMINI_API_KEY: str = ""

    GEMINI_LIVE_MODEL: str = (
        "gemini-3.1-flash-live-preview"
    )

    GEMINI_SUMMARY_MODEL: str = (
        "gemini-2.0-flash"
    )

    GEMINI_ANALYZER_MODEL: str = (
        "gemini-2.0-flash"
    )

    # ==========================================================
    # Voice
    # ==========================================================

    DEFAULT_LANGUAGE: str = "en-IN"

    SUPPORTED_LANGUAGES: str = (
        "en-IN,hi-IN"
    )

    MAX_CALL_DURATION_SECONDS: int = 1800

    CALL_IDLE_TIMEOUT_SECONDS: int = 60

    # ==========================================================
    # WhatsApp / SMS
    # ==========================================================

    WHATSAPP_ENABLED: bool = False

    SMS_ENABLED: bool = False

    # ==========================================================
    # Other Services
    # ==========================================================

    VOX_API_KEY: str = ""

    SENTRY_DSN: str = ""

    # ==========================================================
    # Logging
    # ==========================================================

    LOG_LEVEL: str = "INFO"

    # ==========================================================
    # Security
    # ==========================================================

    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # ==========================================================
    # Cache / Rate Limiting
    # ==========================================================

    RATE_LIMIT_ENABLED: bool = True

    RATE_LIMIT_REQUESTS: int = 100

    RATE_LIMIT_WINDOW_SECONDS: int = 60

    # ==========================================================
    # Helpers
    # ==========================================================

    def async_db_url(self) -> str:
        """
        Return an async-compatible SQLAlchemy database URL.

        SQLite:
            sqlite:///...
            ->
            sqlite+aiosqlite:///...

        PostgreSQL:
            postgres://...
            postgresql://...
            ->
            postgresql+asyncpg://...
        """

        url = self.DATABASE_URL.strip()

        if url.startswith("sqlite"):

            if "+aiosqlite" in url:
                return url

            return re.sub(
                r"^sqlite:///",
                "sqlite+aiosqlite:///",
                url,
            )

        return re.sub(
            r"^postgres(?:ql)?://",
            "postgresql+asyncpg://",
            url,
        )

    def alembic_db_url(self) -> str:
        """
        Return a synchronous database URL for Alembic migrations.
        """

        url = self.DATABASE_URL.strip()

        if url.startswith("sqlite+aiosqlite://"):
            return url.replace(
                "sqlite+aiosqlite://",
                "sqlite://",
                1,
            )

        if url.startswith("sqlite:///"):
            return url

        if url.startswith("postgresql+asyncpg://"):
            return url.replace(
                "postgresql+asyncpg://",
                "postgresql+psycopg://",
                1,
            )

        if url.startswith("postgresql://"):
            return url.replace(
                "postgresql://",
                "postgresql+psycopg://",
                1,
            )

        if url.startswith("postgres://"):
            return url.replace(
                "postgres://",
                "postgresql+psycopg://",
                1,
            )

        return url

    def allowed_origins_list(self) -> list[str]:
        """
        Convert comma-separated CORS origins into a list.
        """

        origins = self.ALLOWED_ORIGINS.strip()

        if not origins:
            return []

        if origins == "*":
            return ["*"]

        return [
            origin.strip().rstrip("/")
            for origin in origins.split(",")
            if origin.strip()
        ]

    def supported_languages_list(self) -> list[str]:
        """
        Return supported voice languages.
        """

        return [
            language.strip()
            for language in self.SUPPORTED_LANGUAGES.split(",")
            if language.strip()
        ]

    @property
    def is_production(self) -> bool:
        return self.APP_ENV == "production"

    @property
    def is_development(self) -> bool:
        return self.APP_ENV == "development"

    # ==========================================================
    # Validators
    # ==========================================================

    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret_key(cls, value: str) -> str:
        """
        Never allow an empty/default secret key in production.
        """

        if not value:
            raise ValueError(
                "SECRET_KEY must be set in environment variables."
            )

        if len(value) < 32:
            raise ValueError(
                "SECRET_KEY must contain at least 32 characters."
            )

        return value

    @field_validator("ALLOWED_ORIGINS")
    @classmethod
    def validate_cors(cls, value: str) -> str:
        return value.strip()

    @field_validator("LOG_LEVEL")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        value = value.upper()

        allowed = {
            "DEBUG",
            "INFO",
            "WARNING",
            "ERROR",
            "CRITICAL",
        }

        if value not in allowed:
            raise ValueError(
                f"Invalid LOG_LEVEL: {value}"
            )

        return value


@lru_cache
def get_settings() -> Settings:
    """
    Return cached application settings.

    Using a cached dependency makes settings easy to override
    in tests.
    """

    return Settings()


settings = get_settings()