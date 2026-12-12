from unittest.mock import Mock

import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient

from app.core import rate_limit


# Uses the Cloudflare visitor IP when it contains a valid IPv4 address.
def test_get_client_ip_ipv4():
    app = FastAPI()

    @app.get("/test")
    def test_endpoint(request: Request):
        return {"ip": rate_limit.get_client_ip(request)}

    response = TestClient(app).get(
        "/test",
        headers={"CF-Connecting-IP": "203.0.113.10"},
    )

    assert response.status_code == 200
    assert response.json()["ip"] == "203.0.113.10"


# Uses the Cloudflare visitor IP when it contains a valid IPv6 address.
def test_get_client_ip_ipv6():
    app = FastAPI()

    @app.get("/test")
    def test_endpoint(request: Request):
        return {"ip": rate_limit.get_client_ip(request)}

    response = TestClient(app).get(
        "/test",
        headers={"CF-Connecting-IP": "2001:db8::1"},
    )

    assert response.status_code == 200
    assert response.json()["ip"] == "2001:db8::1"


# Falls back to the connection IP when the Cloudflare header is missing.
def test_get_client_ip_missing_header():
    app = FastAPI()

    @app.get("/test")
    def test_endpoint(request: Request):
        return {"ip": rate_limit.get_client_ip(request)}

    response = TestClient(app).get("/test")

    assert response.status_code == 200
    assert response.json()["ip"] == "testclient"


# Falls back to the connection IP when the Cloudflare header is invalid.
def test_get_client_ip_invalid_header():
    app = FastAPI()

    @app.get("/test")
    def test_endpoint(request: Request):
        return {"ip": rate_limit.get_client_ip(request)}

    response = TestClient(app).get(
        "/test",
        headers={"CF-Connecting-IP": "not-an-ip"},
    )

    assert response.status_code == 200
    assert response.json()["ip"] == "testclient"


# Allows requests that remain within the configured limit.
def test_check_rate_limit_within_limit(monkeypatch):
    mock_redis = Mock()
    mock_redis.eval.return_value = [3, 45]

    monkeypatch.setattr(
        rate_limit,
        "get_redis_client",
        lambda: mock_redis,
    )

    blocked, retry_after = rate_limit.check_rate_limit(
        identifier="127.0.0.1",
        scope="login",
        limit=5,
        window_seconds=60,
    )

    assert blocked is False
    assert retry_after == 45
    mock_redis.eval.assert_called_once()


# Blocks requests that exceed the configured limit.
def test_check_rate_limit_exceeded(monkeypatch):
    mock_redis = Mock()
    mock_redis.eval.return_value = [6, 30]

    monkeypatch.setattr(
        rate_limit,
        "get_redis_client",
        lambda: mock_redis,
    )

    blocked, retry_after = rate_limit.check_rate_limit(
        identifier="127.0.0.1",
        scope="login",
        limit=5,
        window_seconds=60,
    )

    assert blocked is True
    assert retry_after == 30


# Allows the final request at the configured limit.
def test_check_rate_limit_at_limit(monkeypatch):
    mock_redis = Mock()
    mock_redis.eval.return_value = [5, 20]

    monkeypatch.setattr(
        rate_limit,
        "get_redis_client",
        lambda: mock_redis,
    )

    blocked, retry_after = rate_limit.check_rate_limit(
        identifier="127.0.0.1",
        scope="login",
        limit=5,
        window_seconds=60,
    )

    assert blocked is False
    assert retry_after == 20


# Rejects an empty identifier.
def test_check_rate_limit_empty_identifier():
    with pytest.raises(
        ValueError,
        match="identifier and scope cannot be empty",
    ):
        rate_limit.check_rate_limit(
            identifier="",
            scope="login",
            limit=5,
            window_seconds=60,
        )


# Rejects invalid limits and window durations.
@pytest.mark.parametrize(
    ("limit", "window_seconds"),
    [
        (0, 60),
        (-1, 60),
        (5, 0),
        (5, -1),
    ],
)
def test_check_rate_limit_invalid_parameters(limit, window_seconds):
    with pytest.raises(ValueError, match="must be positive"):
        rate_limit.check_rate_limit(
            identifier="127.0.0.1",
            scope="login",
            limit=limit,
            window_seconds=window_seconds,
        )


# Rejects an empty rate-limit scope.
def test_check_rate_limit_empty_scope():
    with pytest.raises(
        ValueError,
        match="identifier and scope cannot be empty",
    ):
        rate_limit.check_rate_limit(
            identifier="127.0.0.1",
            scope="",
            limit=5,
            window_seconds=60,
        )


# Allows requests that remain within the configured limit.
def test_rate_limit_dependency_allows_request(monkeypatch):
    monkeypatch.setattr(
        rate_limit,
        "check_rate_limit",
        lambda **kwargs: (False, 60),
    )

    app = FastAPI()

    @app.get(
        "/test",
        dependencies=[Depends(rate_limit.rate_limit_dependency("login", 5, 60))],
    )
    def test_endpoint():
        return {"status": "ok"}

    response = TestClient(app).get("/test")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


# Rejects requests that exceed the configured limit.
def test_rate_limit_dependency_blocks_request(monkeypatch):
    monkeypatch.setattr(
        rate_limit,
        "check_rate_limit",
        lambda **kwargs: (True, 30),
    )

    app = FastAPI()

    @app.get(
        "/test",
        dependencies=[Depends(rate_limit.rate_limit_dependency("login", 5, 60))],
    )
    def test_endpoint():
        return {"status": "ok"}

    response = TestClient(app).get("/test")

    assert response.status_code == 429
    assert response.json()["detail"] == ("Too many requests. Please try again later.")
    assert response.headers["Retry-After"] == "30"
