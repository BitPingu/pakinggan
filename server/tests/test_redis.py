from unittest.mock import Mock

import pytest

from app.core import redis as redis_module


# Clears the cached Redis client between tests.
@pytest.fixture(autouse=True)
def clear_redis_client_cache():
    redis_module.get_redis_client.cache_clear()
    yield
    redis_module.get_redis_client.cache_clear()


# Rejects missing Redis credentials.
def test_get_redis_client_missing_credentials(monkeypatch):
    monkeypatch.setattr(redis_module.settings, "UPSTASH_REDIS_REST_URL", None)
    monkeypatch.setattr(redis_module.settings, "UPSTASH_REDIS_REST_TOKEN", None)

    with pytest.raises(RuntimeError, match="credentials are not configured"):
        redis_module.get_redis_client()


# Creates a Redis client using the configured credentials.
def test_get_redis_client_success(monkeypatch):
    monkeypatch.setattr(
        redis_module.settings,
        "UPSTASH_REDIS_REST_URL",
        "https://example.upstash.io",
    )
    monkeypatch.setattr(
        redis_module.settings,
        "UPSTASH_REDIS_REST_TOKEN",
        "test-token",
    )

    mock_redis = Mock()
    monkeypatch.setattr(redis_module, "Redis", mock_redis)

    client = redis_module.get_redis_client()

    assert client is mock_redis.return_value
    mock_redis.assert_called_once_with(
        url="https://example.upstash.io",
        token="test-token",
    )


# Reuses the cached Redis client.
def test_get_redis_client_cached(monkeypatch):
    monkeypatch.setattr(
        redis_module.settings,
        "UPSTASH_REDIS_REST_URL",
        "https://example.upstash.io",
    )
    monkeypatch.setattr(
        redis_module.settings,
        "UPSTASH_REDIS_REST_TOKEN",
        "test-token",
    )

    mock_redis = Mock()
    monkeypatch.setattr(redis_module, "Redis", mock_redis)

    first_client = redis_module.get_redis_client()
    second_client = redis_module.get_redis_client()

    assert first_client is second_client
    mock_redis.assert_called_once()
