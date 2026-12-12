import os
from typing import Literal

from cryptography.fernet import Fernet
from pydantic import AnyHttpUrl, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str
    TEST_DATABASE_URL: str | None = None  # optional

    # Authentication configuration.
    JWT_SECRET_KEY: str = Field(min_length=32)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_SESSION_INACTIVITY_DAYS: int = Field(default=7, gt=0)
    REFRESH_SESSION_ABSOLUTE_DAYS: int = Field(default=90, gt=0)

    # Redis rate-limiting configuration.
    UPSTASH_REDIS_REST_URL: str | None = None
    UPSTASH_REDIS_REST_TOKEN: str | None = None

    # Last.fm API configuration.
    LASTFM_API_KEY: str
    LASTFM_SHARED_SECRET: str
    LASTFM_ENCRYPTION_KEY: str

    # Ensures the Last.fm encryption key is a valid Fernet key.
    @field_validator("LASTFM_ENCRYPTION_KEY")
    @classmethod
    def validate_lastfm_encryption_key(cls, value: str) -> str:
        try:
            Fernet(value.encode())
        except ValueError as exc:
            raise ValueError(
                "LASTFM_ENCRYPTION_KEY must be a valid Fernet key."
            ) from exc

        return value

    # Application URL configuration.
    FRONTEND_URL: AnyHttpUrl = "http://localhost:5173"
    BACKEND_URL: AnyHttpUrl = "http://localhost:8000"

    # Identifies the application environment for environment-specific settings.
    ENVIRONMENT: Literal["development", "production"] = "development"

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

    # Ensures the absolute session lifetime is not shorter than inactivity.
    @model_validator(mode="after")
    def validate_refresh_session_durations(self):
        if self.REFRESH_SESSION_ABSOLUTE_DAYS < self.REFRESH_SESSION_INACTIVITY_DAYS:
            raise ValueError(
                "Absolute session duration must be greater than or equal "
                "to inactivity duration."
            )

        return self

    # Requires HTTPS for application URLs in production.
    @model_validator(mode="after")
    def validate_production_urls(self):
        if self.ENVIRONMENT == "production":
            if self.FRONTEND_URL.scheme != "https":
                raise ValueError("FRONTEND_URL must use HTTPS in production.")

            if self.BACKEND_URL.scheme != "https":
                raise ValueError("BACKEND_URL must use HTTPS in production.")

        return self

    model_config = SettingsConfigDict(
        env_file=os.getenv("ENV_FILE", ".env"),
        env_file_encoding="utf-8",
    )


settings = Settings()
