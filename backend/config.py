from __future__ import annotations

import re

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application Settings
    Loaded automatically from .env
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ==========================================================
    # Application
    # ==========================================================

    DEBUG: bool = False
    SECRET_KEY: str = "change-me-in-production"

    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # ==========================================================
    # Database
    # ==========================================================

    DATABASE_URL: str = "sqlite+aiosqlite:///./receptionist.db"

    # ==========================================================
    # Redis
    # ==========================================================

    REDIS_URL: str = "redis://localhost:6379/0"

    # ==========================================================
    # CORS
    # ==========================================================

    ALLOWED_ORIGINS: str = "*"

    # ==========================================================
    # Twilio
    # ==========================================================

    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_PHONE_NUMBER: str = ""

    PUBLIC_URL: str = ""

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
    # Other Services
    # ==========================================================

    VOX_API_KEY: str = ""

    SENTRY_DSN: str = ""

    # ==========================================================
    # Helpers
    # ==========================================================

    def async_db_url(self) -> str:
        """
        Convert sync database URLs into async URLs.
        """

        if self.DATABASE_URL.startswith("sqlite"):

            if "+aiosqlite" not in self.DATABASE_URL:

                return re.sub(
                    r"^sqlite:///",
                    "sqlite+aiosqlite:///",
                    self.DATABASE_URL,
                )

            return self.DATABASE_URL

        return re.sub(
            r"^postgres(ql)?://",
            "postgresql+asyncpg://",
            self.DATABASE_URL,
        )

    def allowed_origins_list(self) -> list[str]:
        """
        Return CORS origins as list.
        """

        if self.ALLOWED_ORIGINS.strip() == "*":
            return ["*"]

        return [
            origin.strip()
            for origin in self.ALLOWED_ORIGINS.split(",")
            if origin.strip()
        ]


settings = Settings()