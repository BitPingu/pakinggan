import pytest
from pydantic import ValidationError

from app.core.config import Settings


# Provides the required configuration values for testing.
def get_valid_settings():
    return {
        "DATABASE_URL": "sqlite:///./test.db",
        "JWT_SECRET_KEY": "test-secret",
        "LASTFM_API_KEY": "test-api-key",
        "LASTFM_SHARED_SECRET": "test-shared-secret",
        "LASTFM_ENCRYPTION_KEY": "test-encryption-key",
    }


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
