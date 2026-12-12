from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest

from app.core.security import (
    hash_password_reset_token,
    hash_refresh_token,
    verify_password,
)
from app.models.refresh_session import RefreshSession
from app.models.user import User

FORGOT_PASSWORD_MESSAGE = (
    "If an account exists with that email, a password-reset link will be sent."
)


@pytest.fixture(autouse=True)
def mock_forgot_password_rate_limit(monkeypatch):
    monkeypatch.setattr(
        "app.routers.users.check_rate_limit",
        lambda **kwargs: (False, 3600),
    )


# An existing email generates a reset token and sends a reset email.
@patch("app.routers.users.send_password_reset_email")
def test_forgot_password_existing_email(mock_send_email, client, user, db_session):
    response = client.post(
        "/api/users/forgot-password",
        json={"email": user["email"]},
    )

    assert response.status_code == 200
    assert response.json() == {"message": FORGOT_PASSWORD_MESSAGE}

    # Verifies that a reset token was stored as a hash.
    user_record = db_session.query(User).filter(User.id == user["id"]).first()

    assert user_record.password_reset_token_hash is not None
    assert len(user_record.password_reset_token_hash) == 64

    # Verifies that the reset token expires in approximately 30 minutes.
    assert user_record.password_reset_expires_at is not None

    expiration = user_record.password_reset_expires_at
    if expiration.tzinfo is None:
        expiration = expiration.replace(tzinfo=timezone.utc)

    remaining_time = expiration - datetime.now(timezone.utc)

    assert timedelta(minutes=29) < remaining_time <= timedelta(minutes=30)

    # Verifies that the reset email contains the generated link.
    mock_send_email.assert_called_once()

    recipient, reset_url = mock_send_email.call_args.args

    assert recipient == user["email"]
    assert "reset-password?token=" in reset_url

    # The plaintext token is not stored in the database.
    token = reset_url.split("token=", 1)[1]
    assert user_record.password_reset_token_hash == (hash_password_reset_token(token))


# A nonexistent email receives the same generic response.
@patch("app.routers.users.send_password_reset_email")
def test_forgot_password_nonexistent_email(mock_send_email, client):
    response = client.post(
        "/api/users/forgot-password",
        json={"email": "unknown@example.com"},
    )

    assert response.status_code == 200
    assert response.json() == {"message": FORGOT_PASSWORD_MESSAGE}

    # No email is sent when the account does not exist.
    mock_send_email.assert_not_called()


# Invalid email addresses are rejected.
def test_forgot_password_invalid_email(client):
    response = client.post(
        "/api/users/forgot-password",
        json={"email": "not-an-email"},
    )

    assert response.status_code == 422


# Password-reset requests are rate-limited by normalized email address.
@patch("app.routers.users.check_rate_limit", return_value=(False, 3600))
@patch("app.routers.users.send_password_reset_email")
def test_forgot_password_rate_limit_identifier(
    mock_send_email,
    mock_check_rate_limit,
    client,
):
    response = client.post(
        "/api/users/forgot-password",
        json={"email": "  GAVIN@example.com  "},
    )

    assert response.status_code == 200

    mock_check_rate_limit.assert_called_once_with(
        identifier="gavin@example.com",
        scope="forgot-password-email",
        limit=3,
        window_seconds=3600,
    )


# Exceeding the password-reset rate limit returns HTTP 429.
@patch("app.routers.users.check_rate_limit", return_value=(True, 1800))
@patch("app.routers.users.send_password_reset_email")
def test_forgot_password_rate_limit_exceeded(
    mock_send_email,
    mock_check_rate_limit,
    client,
):
    response = client.post(
        "/api/users/forgot-password",
        json={"email": "gavin@example.com"},
    )

    assert response.status_code == 429
    assert response.json()["detail"] == (
        "Too many password-reset requests. Please try again later."
    )
    assert response.headers["Retry-After"] == "1800"

    mock_check_rate_limit.assert_called_once()
    mock_send_email.assert_not_called()


# Email delivery failures do not expose account information or leave
# a reset token active.
@patch(
    "app.routers.users.send_password_reset_email",
    side_effect=Exception("SMTP connection failed"),
)
def test_forgot_password_email_failure(mock_send_email, client, user, db_session):
    response = client.post(
        "/api/users/forgot-password",
        json={"email": user["email"]},
    )

    assert response.status_code == 200
    assert response.json() == {"message": FORGOT_PASSWORD_MESSAGE}

    mock_send_email.assert_called_once()

    user_record = db_session.query(User).filter(User.id == user["id"]).first()

    assert user_record.password_reset_token_hash is None
    assert user_record.password_reset_expires_at is None


# A failed email request cannot clear a newer password-reset token.
@patch("app.routers.users.send_password_reset_email")
def test_forgot_password_failure_preserves_newer_token(
    mock_send_email, client, user, db_session
):
    newer_token_hash = hash_password_reset_token("newer-reset-token")
    newer_expiration = datetime.now(timezone.utc) + timedelta(minutes=30)

    def fail_after_newer_request(*args):
        user_record = db_session.query(User).filter(User.id == user["id"]).first()
        user_record.password_reset_token_hash = newer_token_hash
        user_record.password_reset_expires_at = newer_expiration
        db_session.commit()

        raise Exception("SMTP connection failed")

    mock_send_email.side_effect = fail_after_newer_request

    response = client.post(
        "/api/users/forgot-password",
        json={"email": user["email"]},
    )

    assert response.status_code == 200

    assert response.json() == {"message": FORGOT_PASSWORD_MESSAGE}

    user_record = db_session.query(User).filter(User.id == user["id"]).first()

    assert user_record.password_reset_token_hash == newer_token_hash
    assert user_record.password_reset_expires_at == newer_expiration


# A valid reset token allows a user to reset their password.
def test_reset_password_success(client, user, db_session):
    token = "valid-reset-token"

    user_record = db_session.query(User).filter(User.id == user["id"]).first()
    user_record.password_reset_token_hash = hash_password_reset_token(token)
    user_record.password_reset_expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=30
    )
    db_session.commit()

    response = client.post(
        "/api/users/reset-password",
        json={
            "token": token,
            "new_password": "newsecurepassword123",
        },
    )

    assert response.status_code == 200
    assert response.json() == {"message": "Your password has been reset successfully."}

    db_session.refresh(user_record)

    assert verify_password("newsecurepassword123", user_record.hashed_password)
    assert user_record.password_reset_token_hash is None
    assert user_record.password_reset_expires_at is None
    assert user_record.token_version == 1


# An invalid reset token is rejected.
def test_reset_password_invalid_token(client):
    response = client.post(
        "/api/users/reset-password",
        json={
            "token": "invalid-reset-token",
            "new_password": "newsecurepassword123",
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid or expired password-reset token."


# An expired reset token is rejected.
def test_reset_password_expired_token(client, user, db_session):
    token = "expired-reset-token"

    user_record = db_session.query(User).filter(User.id == user["id"]).first()
    user_record.password_reset_token_hash = hash_password_reset_token(token)
    user_record.password_reset_expires_at = datetime.now(timezone.utc) - timedelta(
        minutes=1
    )
    db_session.commit()

    response = client.post(
        "/api/users/reset-password",
        json={
            "token": token,
            "new_password": "newsecurepassword123",
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid or expired password-reset token."


# A reset token cannot be reused after a successful password reset.
def test_reset_password_token_reuse(client, user, db_session):
    token = "single-use-reset-token"

    user_record = db_session.query(User).filter(User.id == user["id"]).first()
    user_record.password_reset_token_hash = hash_password_reset_token(token)
    user_record.password_reset_expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=30
    )
    db_session.commit()

    payload = {
        "token": token,
        "new_password": "newsecurepassword123",
    }

    first_response = client.post("/api/users/reset-password", json=payload)
    second_response = client.post("/api/users/reset-password", json=payload)

    assert first_response.status_code == 200
    assert second_response.status_code == 400


# The new password works and the old password no longer works.
def test_reset_password_login(client, user, db_session):
    token = "login-reset-token"

    user_record = db_session.query(User).filter(User.id == user["id"]).first()
    user_record.password_reset_token_hash = hash_password_reset_token(token)
    user_record.password_reset_expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=30
    )
    db_session.commit()

    reset_response = client.post(
        "/api/users/reset-password",
        json={
            "token": token,
            "new_password": "newsecurepassword123",
        },
    )

    assert reset_response.status_code == 200

    new_login = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "newsecurepassword123",
        },
    )

    old_login = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    assert new_login.status_code == 200
    assert old_login.status_code == 401


# Password reset invalidates previously issued access tokens.
def test_reset_password_invalidates_access_token(client, user, db_session):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    access_token = login_response.json()["access_token"]

    token = "session-reset-token"

    user_record = db_session.query(User).filter(User.id == user["id"]).first()
    user_record.password_reset_token_hash = hash_password_reset_token(token)
    user_record.password_reset_expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=30
    )
    db_session.commit()

    reset_response = client.post(
        "/api/users/reset-password",
        json={
            "token": token,
            "new_password": "newsecurepassword123",
        },
    )

    assert reset_response.status_code == 200

    profile_response = client.get(
        "/api/users/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert profile_response.status_code == 401


# Password reset revokes all previously active refresh sessions.
def test_reset_password_revokes_refresh_sessions(client, user, db_session):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    refresh_token = login_response.json()["refresh_token"]

    session = (
        db_session.query(RefreshSession)
        .filter(RefreshSession.token_hash == hash_refresh_token(refresh_token))
        .first()
    )

    assert session is not None
    assert session.revoked_at is None

    token = "refresh-revocation-reset-token"
    user_record = db_session.query(User).filter(User.id == user["id"]).first()
    user_record.password_reset_token_hash = hash_password_reset_token(token)
    user_record.password_reset_expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=30
    )
    db_session.commit()

    response = client.post(
        "/api/users/reset-password",
        json={
            "token": token,
            "new_password": "newsecurepassword123",
        },
    )

    assert response.status_code == 200

    db_session.refresh(session)
    assert session.revoked_at is not None

    refresh_response = client.post(
        "/api/users/refresh",
        json={"refresh_token": refresh_token},
    )

    assert refresh_response.status_code == 401
