import os
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str
    TEST_DATABASE_URL: str | None = None  # optional

    # Authentication configuration.
    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_SESSION_INACTIVITY_DAYS: int = 7
    REFRESH_SESSION_ABSOLUTE_DAYS: int = 90

    # Last.fm API configuration.
    LASTFM_API_KEY: str
    LASTFM_SHARED_SECRET: str
    LASTFM_ENCRYPTION_KEY: str

    # Application URL configuration.
    FRONTEND_URL: str = "http://localhost:5173"
    BACKEND_URL: str = "http://localhost:8000"

    # Email delivery configuration.
    EMAIL_PROVIDER: Literal["mailpit", "resend"] = "mailpit"

    # Mailpit SMTP configuration for local development.
    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 1025
    SMTP_FROM_EMAIL: str = "noreply@pakinggan.local"
    SMTP_USE_TLS: bool = False

    # Resend HTTP API configuration.
    RESEND_API_KEY: str | None = None
    RESEND_FROM_EMAIL: str = "onboarding@resend.dev"

    model_config = SettingsConfigDict(
        env_file=os.getenv("ENV_FILE", ".env"),
        env_file_encoding="utf-8",
    )


settings = Settings()
