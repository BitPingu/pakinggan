from datetime import datetime, timedelta, timezone

from app.core.security import (
    hash_password_reset_token,
    hash_refresh_token,
    verify_password,
)
from app.models.lastfm_connection import LastFMConnection
from app.models.listening_history import ListeningHistory
from app.models.refresh_session import RefreshSession
from app.models.track import Track
from app.models.user import User


# An authenticated user can delete their account with the correct password.
def test_delete_account_success(client, user, db_session):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.request(
        "DELETE",
        "/api/users/me",
        json={"password": "securepassword123"},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 204
    assert response.content == b""

    deleted_user = db_session.query(User).filter(User.id == user["id"]).first()

    assert deleted_user is None


# An incorrect password prevents account deletion.
def test_delete_account_incorrect_password(client, user, db_session):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.request(
        "DELETE",
        "/api/users/me",
        json={"password": "wrongpassword"},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect password."

    existing_user = db_session.query(User).filter(User.id == user["id"]).first()

    assert existing_user is not None


# Account deletion requires authentication.
def test_delete_account_unauthenticated(client, user):
    response = client.request(
        "DELETE",
        "/api/users/me",
        json={"password": "securepassword123"},
    )

    assert response.status_code == 401


# A deleted account can no longer authenticate.
def test_delete_account_cannot_login(client, user):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    delete_response = client.request(
        "DELETE",
        "/api/users/me",
        json={"password": "securepassword123"},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert delete_response.status_code == 204

    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    assert login_response.status_code == 401


# Account deletion removes user-owned records but preserves shared music records.
def test_delete_account_cascades_user_records(client, user, track, db_session):
    user_record = db_session.query(User).filter(User.id == user["id"]).first()
    track_record = db_session.query(Track).filter(Track.id == track["id"]).first()

    # Creates a Last.fm connection belonging to the user.
    lastfm_connection = LastFMConnection(
        user_id=user_record.id,
        lastfm_username="test_lastfm",
        session_key="encrypted-test-session-key",
    )

    # Creates a listening-history entry for the shared track.
    listening_history = ListeningHistory(
        user_id=user_record.id,
        track_id=track_record.id,
        played_at=datetime.now(timezone.utc),
    )

    # Creates a refresh session belonging to the user.
    refresh_session = RefreshSession(
        user_id=user_record.id,
        token_hash="test-refresh-token-hash",
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
        absolute_expires_at=datetime.now(timezone.utc) + timedelta(days=30),
    )

    db_session.add_all([lastfm_connection, listening_history, refresh_session])
    db_session.flush()

    # Authenticates the user to obtain an access token.
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    # Deletes the account.
    response = client.request(
        "DELETE",
        "/api/users/me",
        json={"password": "securepassword123"},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 204

    # Confirms the user and all dependent records were deleted.
    assert db_session.query(User).filter(User.id == user_record.id).first() is None

    assert (
        db_session.query(LastFMConnection)
        .filter(LastFMConnection.user_id == user_record.id)
        .first()
        is None
    )

    assert (
        db_session.query(ListeningHistory)
        .filter(ListeningHistory.user_id == user_record.id)
        .first()
        is None
    )

    assert (
        db_session.query(RefreshSession)
        .filter(RefreshSession.user_id == user_record.id)
        .first()
        is None
    )

    # Confirms the shared track remains in the music library.
    assert (
        db_session.query(Track).filter(Track.id == track_record.id).first() is not None
    )


# An authenticated user can change their password with the correct current password.
def test_change_password_success(client, user, db_session):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.put(
        "/api/users/me/password",
        json={
            "current_password": "securepassword123",
            "new_password": "newsecurepassword123",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "message": "Your password has been changed successfully."
    }

    user_record = db_session.query(User).filter(User.id == user["id"]).first()

    assert verify_password("newsecurepassword123", user_record.hashed_password)
    assert user_record.token_version == 1
    assert user_record.password_reset_token_hash is None
    assert user_record.password_reset_expires_at is None


# An incorrect current password prevents a password change.
def test_change_password_incorrect_password(client, user, db_session):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": "gavin",
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.put(
        "/api/users/me/password",
        json={
            "current_password": "wrongpassword",
            "new_password": "newsecurepassword123",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect password."

    user_record = db_session.query(User).filter(User.id == user["id"]).first()

    assert verify_password("securepassword123", user_record.hashed_password)
    assert user_record.token_version == 0


# A user cannot change their password to its existing value.
def test_change_password_same_password(client, user):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.put(
        "/api/users/me/password",
        json={
            "current_password": "securepassword123",
            "new_password": "securepassword123",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "New password must be different from the current password."
    )


# Password changes require authentication.
def test_change_password_unauthenticated(client):
    response = client.put(
        "/api/users/me/password",
        json={
            "current_password": "securepassword123",
            "new_password": "newsecurepassword123",
        },
    )

    assert response.status_code == 401


# A new password must meet the minimum length requirement.
def test_change_password_short_new_password(client, user):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.put(
        "/api/users/me/password",
        json={
            "current_password": "securepassword123",
            "new_password": "short",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 422


# The new password works and the old password no longer works.
def test_change_password_login(client, user):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    change_response = client.put(
        "/api/users/me/password",
        json={
            "current_password": "securepassword123",
            "new_password": "newsecurepassword123",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert change_response.status_code == 200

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


# Changing a password invalidates previously issued access tokens.
def test_change_password_invalidates_access_token(client, user):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    access_token = login_response.json()["access_token"]

    change_response = client.put(
        "/api/users/me/password",
        json={
            "current_password": "securepassword123",
            "new_password": "newsecurepassword123",
        },
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert change_response.status_code == 200

    profile_response = client.get(
        "/api/users/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert profile_response.status_code == 401


# Changing a password revokes all existing refresh sessions.
def test_change_password_revokes_refresh_sessions(client, user, db_session):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    access_token = login_response.json()["access_token"]
    refresh_token = login_response.json()["refresh_token"]

    session = (
        db_session.query(RefreshSession)
        .filter(RefreshSession.token_hash == hash_refresh_token(refresh_token))
        .first()
    )

    assert session is not None
    assert session.revoked_at is None

    response = client.put(
        "/api/users/me/password",
        json={
            "current_password": "securepassword123",
            "new_password": "newsecurepassword123",
        },
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200

    db_session.refresh(session)
    assert session.revoked_at is not None

    refresh_response = client.post(
        "/api/users/refresh",
        json={"refresh_token": refresh_token},
    )

    assert refresh_response.status_code == 401


# Changing a password invalidates any outstanding password-reset token.
def test_change_password_invalidates_reset_token(client, user, db_session):
    token = "outstanding-reset-token"

    user_record = db_session.query(User).filter(User.id == user["id"]).first()
    user_record.password_reset_token_hash = hash_password_reset_token(token)
    user_record.password_reset_expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=30
    )
    db_session.commit()

    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    access_token = login_response.json()["access_token"]

    response = client.put(
        "/api/users/me/password",
        json={
            "current_password": "securepassword123",
            "new_password": "newsecurepassword123",
        },
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200

    reset_response = client.post(
        "/api/users/reset-password",
        json={
            "token": token,
            "new_password": "anothersecurepassword123",
        },
    )

    assert reset_response.status_code == 400


# A successful password reset invalidates existing authentication sessions.
def test_reset_password_success(client, user, db_session):
    reset_token = "valid-reset-token"

    user_record = db_session.query(User).filter(User.id == user["id"]).first()
    user_record.password_reset_token_hash = hash_password_reset_token(reset_token)
    user_record.password_reset_expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=30
    )

    # Creates an existing refresh session.
    refresh_session = RefreshSession(
        user_id=user_record.id,
        token_hash="existing-refresh-token-hash",
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
        absolute_expires_at=datetime.now(timezone.utc) + timedelta(days=30),
    )

    db_session.add(refresh_session)
    db_session.commit()

    # Obtains an access token issued before the password reset.
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    access_token = login_response.json()["access_token"]

    response = client.post(
        "/api/users/reset-password",
        json={
            "token": reset_token,
            "new_password": "newsecurepassword123",
        },
    )

    assert response.status_code == 200
    assert response.json() == {"message": "Your password has been reset successfully."}

    db_session.refresh(user_record)
    db_session.refresh(refresh_session)

    assert verify_password("newsecurepassword123", user_record.hashed_password)
    assert user_record.token_version == 1
    assert user_record.password_reset_token_hash is None
    assert user_record.password_reset_expires_at is None
    assert refresh_session.revoked_at is not None

    # The access token issued before the reset is no longer valid.
    profile_response = client.get(
        "/api/users/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert profile_response.status_code == 401

    # The old password no longer works.
    old_login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    assert old_login_response.status_code == 401


# An authenticated user can change their email with the correct password.
def test_change_email_success(client, user, db_session):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.put(
        "/api/users/me/email",
        json={
            "email": "newemail@example.com",
            "current_password": "securepassword123",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json() == {"message": "Your email has been changed successfully."}

    user_record = db_session.query(User).filter(User.id == user["id"]).first()

    assert user_record.email == "newemail@example.com"
    assert user_record.token_version == 0


# An incorrect current password prevents an email change.
def test_change_email_incorrect_password(client, user, db_session):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.put(
        "/api/users/me/email",
        json={
            "email": "newemail@example.com",
            "current_password": "wrongpassword",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect password."

    user_record = db_session.query(User).filter(User.id == user["id"]).first()

    assert user_record.email == user["email"]


# A user cannot change their email to its existing value.
def test_change_email_same_email(client, user):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.put(
        "/api/users/me/email",
        json={
            "email": user["email"],
            "current_password": "securepassword123",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "New email must be different from the current email."
    )


# A user cannot change their email to one already registered.
def test_change_email_duplicate_email(client, user, db_session):
    client.post(
        "/api/users/",
        json={
            "username": "another_user",
            "email": "existing@example.com",
            "password": "securepassword123",
        },
    )

    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.put(
        "/api/users/me/email",
        json={
            "email": "existing@example.com",
            "current_password": "securepassword123",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Email already registered."

    user_record = db_session.query(User).filter(User.id == user["id"]).first()

    assert user_record.email == user["email"]


# Email changes require authentication.
def test_change_email_unauthenticated(client):
    response = client.put(
        "/api/users/me/email",
        json={
            "email": "newemail@example.com",
            "current_password": "securepassword123",
        },
    )

    assert response.status_code == 401


# Invalid email addresses are rejected.
def test_change_email_invalid_email(client, user):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.put(
        "/api/users/me/email",
        json={
            "email": "not-an-email",
            "current_password": "securepassword123",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 422


# Changing an email invalidates any outstanding password-reset token.
def test_change_email_invalidates_reset_token(client, user, db_session):
    token = "outstanding-reset-token"

    user_record = db_session.query(User).filter(User.id == user["id"]).first()
    user_record.password_reset_token_hash = hash_password_reset_token(token)
    user_record.password_reset_expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=30
    )
    db_session.commit()

    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    access_token = login_response.json()["access_token"]

    response = client.put(
        "/api/users/me/email",
        json={
            "email": "newemail@example.com",
            "current_password": "securepassword123",
        },
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200

    db_session.refresh(user_record)

    assert user_record.password_reset_token_hash is None
    assert user_record.password_reset_expires_at is None

    reset_response = client.post(
        "/api/users/reset-password",
        json={
            "token": token,
            "new_password": "anothersecurepassword123",
        },
    )

    assert reset_response.status_code == 400


# Changes the authenticated user's username successfully.
def test_change_username_success(client, user, db_session):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.put(
        "/api/users/me/username",
        json={
            "username": "new_gavin",
            "current_password": "securepassword123",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "message": "Your username has been changed successfully."
    }

    # Confirms the username was updated without invalidating the session.
    profile_response = client.get(
        "/api/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert profile_response.status_code == 200
    assert profile_response.json()["username"] == "new_gavin"

    user_record = db_session.query(User).filter(User.id == user["id"]).first()

    assert user_record.username == "new_gavin"
    assert user_record.token_version == 0


# An incorrect current password prevents a username change.
def test_change_username_incorrect_password(client, user, db_session):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.put(
        "/api/users/me/username",
        json={
            "username": "new_gavin",
            "current_password": "wrongpassword",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect password."

    user_record = db_session.query(User).filter(User.id == user["id"]).first()

    assert user_record.username == user["username"]


# Prevents changing the username to its existing value.
def test_change_username_same_username(client, user):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.put(
        "/api/users/me/username",
        json={
            "username": user["username"],
            "current_password": "securepassword123",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "New username must be different from the current username."
    )


# Prevents changing to a username already registered to another account.
def test_change_username_duplicate_username(client, user):
    client.post(
        "/api/users/",
        json={
            "username": "another_user",
            "email": "another@example.com",
            "password": "securepassword123",
        },
    )

    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.put(
        "/api/users/me/username",
        json={
            "username": "another_user",
            "current_password": "securepassword123",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Username already registered."


# Requires authentication to change a username.
def test_change_username_unauthenticated(client):
    response = client.put(
        "/api/users/me/username",
        json={
            "username": "new_gavin",
            "current_password": "securepassword123",
        },
    )

    assert response.status_code == 401


# Rejects usernames shorter than three characters.
def test_change_username_short_username(client, user):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.put(
        "/api/users/me/username",
        json={
            "username": "ab",
            "current_password": "securepassword123",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 422


# Rejects usernames longer than fifty characters.
def test_change_username_long_username(client, user):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.put(
        "/api/users/me/username",
        json={
            "username": "a" * 51,
            "current_password": "securepassword123",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 422


# Rejects usernames containing only whitespace.
def test_change_username_whitespace_username(client, user):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.put(
        "/api/users/me/username",
        json={
            "username": "   ",
            "current_password": "securepassword123",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "Username cannot be empty."


# Removes surrounding whitespace when changing a username.
def test_change_username_trims_whitespace(client, user):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.put(
        "/api/users/me/username",
        json={
            "username": "  new_gavin  ",
            "current_password": "securepassword123",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200

    profile_response = client.get(
        "/api/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert profile_response.status_code == 200
    assert profile_response.json()["username"] == "new_gavin"


# Allows logging in with the updated username instead of the old one.
def test_change_username_login(client, user):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    change_response = client.put(
        "/api/users/me/username",
        json={
            "username": "new_gavin",
            "current_password": "securepassword123",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert change_response.status_code == 200

    new_login_response = client.post(
        "/api/users/login",
        json={
            "username": "new_gavin",
            "password": "securepassword123",
        },
    )

    old_login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    assert new_login_response.status_code == 200
    assert "access_token" in new_login_response.json()
    assert old_login_response.status_code == 401
