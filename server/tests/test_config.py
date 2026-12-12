import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app.core.config import Settings


# Provides the required configuration values for testing.
def get_valid_settings():
    return {
        "DATABASE_URL": "sqlite:///./test.db",
        "JWT_SECRET_KEY": "test-secret-key-for-testing-only-32-chars",
        "LASTFM_API_KEY": "test-api-key",
        "LASTFM_SHARED_SECRET": "test-shared-secret",
        "LASTFM_ENCRYPTION_KEY": Fernet.generate_key().decode(),
    }


# Rejects JWT signing secrets shorter than 32 characters.
def test_jwt_secret_key_requires_minimum_length():
    with pytest.raises(ValidationError):
        Settings(
            **{
                **get_valid_settings(),
                "JWT_SECRET_KEY": "too-short",
            }
        )


# Refresh-session durations use their expected defaults.
def test_refresh_session_duration_defaults():
    settings = Settings(**get_valid_settings())

    assert settings.REFRESH_SESSION_INACTIVITY_DAYS == 7
    assert settings.REFRESH_SESSION_ABSOLUTE_DAYS == 90


# Valid refresh-session durations are accepted.
def test_valid_refresh_session_durations():
    settings = Settings(
        **get_valid_settings(),
        REFRESH_SESSION_INACTIVITY_DAYS=7,
        REFRESH_SESSION_ABSOLUTE_DAYS=30,
    )

    assert settings.REFRESH_SESSION_INACTIVITY_DAYS == 7
    assert settings.REFRESH_SESSION_ABSOLUTE_DAYS == 30


# Equal inactivity and absolute durations are accepted.
def test_equal_refresh_session_durations():
    settings = Settings(
        **get_valid_settings(),
        REFRESH_SESSION_INACTIVITY_DAYS=7,
        REFRESH_SESSION_ABSOLUTE_DAYS=7,
    )

    assert settings.REFRESH_SESSION_INACTIVITY_DAYS == 7
    assert settings.REFRESH_SESSION_ABSOLUTE_DAYS == 7


# Nonpositive refresh-session durations are rejected.
@pytest.mark.parametrize("duration", [0, -1, -30])
@pytest.mark.parametrize(
    "setting",
    [
        "REFRESH_SESSION_INACTIVITY_DAYS",
        "REFRESH_SESSION_ABSOLUTE_DAYS",
    ],
)
def test_invalid_refresh_session_duration(setting, duration):
    with pytest.raises(ValidationError):
        Settings(**get_valid_settings(), **{setting: duration})


# Absolute session duration cannot be shorter than inactivity duration.
def test_absolute_duration_shorter_than_inactivity():
    with pytest.raises(ValidationError):
        Settings(
            **get_valid_settings(),
            REFRESH_SESSION_INACTIVITY_DAYS=30,
            REFRESH_SESSION_ABSOLUTE_DAYS=7,
        )


# Development environment accepts HTTP application URLs.
def test_development_environment_allows_http_urls():
    settings = Settings(
        **get_valid_settings(),
        ENVIRONMENT="development",
        FRONTEND_URL="http://localhost:5173",
        BACKEND_URL="http://localhost:8000",
    )

    assert settings.FRONTEND_URL.scheme == "http"
    assert settings.BACKEND_URL.scheme == "http"


# Production environment accepts HTTPS application URLs.
def test_production_environment_requires_https_urls():
    settings = Settings(
        **get_valid_settings(),
        ENVIRONMENT="production",
        FRONTEND_URL="https://pakinggan.example",
        BACKEND_URL="https://api.pakinggan.example",
    )

    assert settings.FRONTEND_URL.scheme == "https"
    assert settings.BACKEND_URL.scheme == "https"


# Production environment rejects HTTP application URLs.
@pytest.mark.parametrize(
    "setting",
    ["FRONTEND_URL", "BACKEND_URL"],
)
def test_production_environment_rejects_http_urls(setting):
    with pytest.raises(ValidationError):
        Settings(
            **get_valid_settings(),
            ENVIRONMENT="production",
            **{setting: "http://localhost:8000"},
        )


# Rejects invalid Last.fm encryption keys.
def test_lastfm_encryption_key_requires_valid_fernet_key():
    with pytest.raises(
        ValidationError,
        match="LASTFM_ENCRYPTION_KEY must be a valid Fernet key.",
    ):
        Settings(
            **{
                **get_valid_settings(),
                "LASTFM_ENCRYPTION_KEY": "invalid-encryption-key",
            }
        )
