from datetime import datetime, timedelta, timezone

from app.core.security import hash_refresh_token
from app.models.refresh_session import RefreshSession


# Creates an authenticated user session and returns its tokens and database record.
def create_authenticated_session(client, db_session):
    response = client.post(
        "/api/users/login",
        json={
            "username": "gavin",
            "password": "securepassword123",
        },
    )
    assert response.status_code == 200

    tokens = response.json()
    session = (
        db_session.query(RefreshSession)
        .filter(
            RefreshSession.token_hash == hash_refresh_token(tokens["refresh_token"])
        )
        .first()
    )

    assert session is not None

    return tokens["access_token"], tokens["refresh_token"], session


# Logging out revokes the current refresh session.
def test_logout_revokes_session(client, user, db_session):
    _, refresh_token, session = create_authenticated_session(client, db_session)

    response = client.post(
        "/api/users/logout",
        json={"refresh_token": refresh_token},
    )

    assert response.status_code == 204

    db_session.refresh(session)
    assert session.revoked_at is not None


# Logging out with an old refresh token does not revoke the rotated session.
def test_logout_rejects_rotated_token(client, user, db_session):
    _, refresh_token, session = create_authenticated_session(client, db_session)

    refresh_response = client.post(
        "/api/users/refresh",
        json={"refresh_token": refresh_token},
    )

    assert refresh_response.status_code == 200
    new_refresh_token = refresh_response.json()["refresh_token"]

    logout_response = client.post(
        "/api/users/logout",
        json={"refresh_token": refresh_token},
    )

    assert logout_response.status_code == 204

    db_session.refresh(session)
    assert session.token_hash == hash_refresh_token(new_refresh_token)
    assert session.revoked_at is None


# A valid refresh token generates new tokens and rotates the session token.
def test_refresh_session_success(client, user, db_session):
    _, refresh_token, session = create_authenticated_session(client, db_session)
    original_expiration = session.expires_at

    response = client.post(
        "/api/users/refresh",
        json={"refresh_token": refresh_token},
    )

    assert response.status_code == 200

    tokens = response.json()

    assert tokens["access_token"]
    assert tokens["refresh_token"] != refresh_token
    assert tokens["token_type"] == "bearer"

    # Verifies that the new refresh token is stored as a hash.
    db_session.refresh(session)

    expiration = session.expires_at
    if expiration.tzinfo is None:
        expiration = expiration.replace(tzinfo=timezone.utc)

    expected_expiration = original_expiration
    if expected_expiration.tzinfo is None:
        expected_expiration = expected_expiration.replace(tzinfo=timezone.utc)

    assert expiration == expected_expiration

    assert session.token_hash == hash_refresh_token(tokens["refresh_token"])
    assert session.token_hash != hash_refresh_token(refresh_token)
    assert session.revoked_at is None


# A rotated refresh token cannot be reused.
def test_refresh_session_rejects_reused_token(client, user, db_session):
    _, refresh_token, _ = create_authenticated_session(client, db_session)

    first_response = client.post(
        "/api/users/refresh",
        json={"refresh_token": refresh_token},
    )

    assert first_response.status_code == 200

    second_response = client.post(
        "/api/users/refresh",
        json={"refresh_token": refresh_token},
    )

    assert second_response.status_code == 401
    assert second_response.json()["detail"] == "Invalid or expired session."


# An invalid refresh token is rejected.
def test_refresh_session_rejects_invalid_token(client):
    response = client.post(
        "/api/users/refresh",
        json={"refresh_token": "invalid-refresh-token"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or expired session."


# An expired refresh session is rejected and revoked.
def test_refresh_session_rejects_expired_session(client, user, db_session):
    _, refresh_token, session = create_authenticated_session(client, db_session)

    session.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()

    response = client.post(
        "/api/users/refresh",
        json={"refresh_token": refresh_token},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or expired session."

    db_session.refresh(session)
    assert session.revoked_at is not None


# A session exceeding its absolute expiration is rejected and revoked.
def test_refresh_session_rejects_absolute_expiration(client, user, db_session):
    _, refresh_token, session = create_authenticated_session(client, db_session)

    session.absolute_expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()

    response = client.post(
        "/api/users/refresh",
        json={"refresh_token": refresh_token},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or expired session."

    db_session.refresh(session)
    assert session.revoked_at is not None


# A revoked refresh session cannot be used to obtain new tokens.
def test_refresh_session_rejects_revoked_session(client, user, db_session):
    _, refresh_token, session = create_authenticated_session(client, db_session)

    session.revoked_at = datetime.now(timezone.utc)
    db_session.commit()

    response = client.post(
        "/api/users/refresh",
        json={"refresh_token": refresh_token},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or expired session."


# Genuine user activity extends the inactivity expiration.
def test_record_activity_extends_session(client, user, db_session):
    access_token, refresh_token, session = create_authenticated_session(
        client, db_session
    )

    now = datetime.now(timezone.utc)
    previous_activity = now - timedelta(hours=1)
    previous_expiration = now + timedelta(days=2)

    session.last_activity_at = previous_activity
    session.expires_at = previous_expiration
    db_session.commit()

    response = client.post(
        "/api/users/me/activity",
        json={"refresh_token": refresh_token},
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200

    db_session.refresh(session)

    last_activity = session.last_activity_at
    if last_activity.tzinfo is None:
        last_activity = last_activity.replace(tzinfo=timezone.utc)

    assert last_activity > previous_activity
    assert session.expires_at > previous_expiration
    assert session.revoked_at is None


# User activity cannot extend a session beyond its absolute expiration.
def test_record_activity_respects_absolute_expiration(client, user, db_session):
    access_token, refresh_token, session = create_authenticated_session(
        client, db_session
    )

    now = datetime.now(timezone.utc)
    absolute_expiration = now + timedelta(days=1)

    session.expires_at = now + timedelta(hours=12)
    session.absolute_expires_at = absolute_expiration
    db_session.commit()

    response = client.post(
        "/api/users/me/activity",
        json={"refresh_token": refresh_token},
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200

    db_session.refresh(session)

    expiration = session.expires_at
    if expiration.tzinfo is None:
        expiration = expiration.replace(tzinfo=timezone.utc)

    assert expiration == absolute_expiration
    assert session.revoked_at is None


# An expired session cannot be extended through user activity.
def test_record_activity_rejects_expired_session(client, user, db_session):
    access_token, refresh_token, session = create_authenticated_session(
        client, db_session
    )

    session.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()

    response = client.post(
        "/api/users/me/activity",
        json={"refresh_token": refresh_token},
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or expired session."

    db_session.refresh(session)
    assert session.revoked_at is not None
