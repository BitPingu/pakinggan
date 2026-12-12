import hashlib
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.core.security import (
    create_access_token,
    create_lastfm_state,
    create_refresh_token,
    decode_access_token,
    decode_lastfm_state,
    get_current_user,
    get_refresh_session_expirations,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.models.user import User


# Passwords are securely hashed using Argon2.
def test_hash_password():
    password = "test-password"
    hashed_password = hash_password(password)

    assert hashed_password != password
    assert hashed_password.startswith("$argon2")


# Correct passwords match their stored hashes.
def test_verify_password():
    password = "test-password"
    hashed_password = hash_password(password)

    assert verify_password(password, hashed_password)


# Incorrect passwords do not match stored hashes.
def test_verify_incorrect_password():
    hashed_password = hash_password("test-password")

    assert not verify_password("wrong-password", hashed_password)


# Refresh tokens are securely generated and returned with their hashes.
def test_create_refresh_token():
    token, token_hash = create_refresh_token()

    assert isinstance(token, str)
    assert len(token) > 0
    assert token_hash == hash_refresh_token(token)
    assert token_hash != token


# Refresh tokens generate unique values.
def test_create_refresh_token_unique():
    token_1, hash_1 = create_refresh_token()
    token_2, hash_2 = create_refresh_token()

    assert token_1 != token_2
    assert hash_1 != hash_2


# Refresh tokens are consistently hashed using SHA-256.
def test_hash_refresh_token():
    token = "test-refresh-token"

    assert hash_refresh_token(token) == hashlib.sha256(token.encode()).hexdigest()


# Refresh sessions receive the configured inactivity and absolute expiration times.
def test_get_refresh_session_expirations():
    expires_at, absolute_expires_at = get_refresh_session_expirations()

    now = datetime.now(timezone.utc)

    expected_expires_at = now + timedelta(days=settings.REFRESH_SESSION_INACTIVITY_DAYS)
    expected_absolute_expires_at = now + timedelta(
        days=settings.REFRESH_SESSION_ABSOLUTE_DAYS
    )

    assert abs((expires_at - expected_expires_at).total_seconds()) < 1
    assert abs((absolute_expires_at - expected_absolute_expires_at).total_seconds()) < 1
    assert expires_at < absolute_expires_at


# Access tokens are generated as strings.
def test_create_access_token():
    token = create_access_token("1", 0)

    assert isinstance(token, str)


# Access tokens contain the user's ID, token version, and expiration.
def test_decode_access_token():
    token = create_access_token("1", 0)
    payload = decode_access_token(token)

    assert payload["sub"] == "1"
    assert payload["ver"] == 0
    assert "exp" in payload


# Access tokens with invalid subjects cannot be decoded.
@pytest.mark.parametrize("subject", ["invalid", "", "-1", "1.5", 1, None, True])
def test_decode_access_token_invalid_subject(subject):
    payload = {
        "sub": subject,
        "ver": 0,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
    }

    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(token)


# Access tokens with invalid token versions cannot be decoded.
@pytest.mark.parametrize("token_version", [-1, True, False, 1.5, "0", None])
def test_decode_access_token_invalid_token_version(token_version):
    payload = {
        "sub": "1",
        "ver": token_version,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
    }

    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(token)


# Access tokens missing required claims cannot be decoded.
@pytest.mark.parametrize(
    "payload",
    [
        {"ver": 0, "exp": datetime.now(timezone.utc) + timedelta(minutes=10)},
        {"sub": "1", "exp": datetime.now(timezone.utc) + timedelta(minutes=10)},
        {"sub": "1", "ver": 0},
    ],
)
def test_decode_access_token_missing_required_claim(payload):
    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(jwt.MissingRequiredClaimError):
        decode_access_token(token)


# Expired access tokens cannot be decoded.
def test_decode_expired_access_token():
    payload = {
        "sub": "1",
        "ver": 0,
        "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
    }

    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token)


# Invalid access tokens cannot be decoded.
def test_decode_invalid_access_token():
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token("invalid-token")


# Valid access tokens identify the corresponding user.
def test_get_current_user_valid_token(db_session, user):
    token = create_access_token(str(user["id"]), 0)

    current_user = get_current_user(token, db_session)

    assert current_user.id == user["id"]
    assert current_user.username == user["username"]


# Access tokens issued before token-version changes are rejected.
def test_get_current_user_stale_token_version(db_session, user):
    token = create_access_token(str(user["id"]), 0)

    db_user = db_session.get(User, user["id"])
    db_user.token_version += 1
    db_session.commit()

    assert db_user.token_version == 1

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(token, db_session)

    assert exc_info.value.status_code == 401


# Access tokens with invalid token versions are rejected during authentication.
@pytest.mark.parametrize(
    "token_version",
    [
        -1,
        True,
        False,
        1.5,
        "0",
        None,
    ],
)
def test_get_current_user_invalid_token_version(db_session, token_version):
    payload = {
        "sub": "1",
        "ver": token_version,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
    }

    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(token, db_session)

    assert exc_info.value.status_code == 401


# Access tokens with invalid user IDs are rejected during authentication.
@pytest.mark.parametrize(
    "subject",
    [
        "invalid",
        "0",
        "-1",
        "1.5",
        "",
        None,
        1,
        1.5,
        True,
    ],
)
def test_get_current_user_invalid_subject(db_session, subject):
    payload = {
        "sub": subject,
        "ver": 0,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
    }

    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(token, db_session)

    assert exc_info.value.status_code == 401


# Invalid access tokens are rejected during authentication.
def test_get_current_user_invalid_token(db_session):
    with pytest.raises(HTTPException) as exc_info:
        get_current_user("invalid-token", db_session)

    assert exc_info.value.status_code == 401


# Expired access tokens are rejected during authentication.
def test_get_current_user_expired_token(db_session):
    payload = {
        "sub": "1",
        "ver": 0,
        "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
    }

    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(token, db_session)

    assert exc_info.value.status_code == 401


# Access tokens referencing nonexistent users are rejected.
def test_get_current_user_nonexistent_user(db_session):
    token = create_access_token("9999", 0)

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(token, db_session)

    assert exc_info.value.status_code == 401


# Last.fm authorization state tokens are generated as strings.
def test_create_lastfm_state():
    token = create_lastfm_state(1)

    assert isinstance(token, str)


# Last.fm authorization state tokens contain the user ID and purpose.
def test_decode_lastfm_state():
    token = create_lastfm_state(1)

    user_id = decode_lastfm_state(token)

    assert user_id == 1


# Last.fm state tokens missing required claims cannot be decoded.
@pytest.mark.parametrize(
    "payload",
    [
        {
            "purpose": "lastfm",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
        },
        {
            "sub": "1",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
        },
        {
            "sub": "1",
            "purpose": "lastfm",
        },
    ],
)
def test_decode_lastfm_state_missing_required_claim(payload):
    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(jwt.MissingRequiredClaimError):
        decode_lastfm_state(token)


# Expired Last.fm authorization state tokens cannot be decoded.
def test_decode_expired_lastfm_state():
    payload = {
        "sub": "1",
        "purpose": "lastfm",
        "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
    }

    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(jwt.ExpiredSignatureError):
        decode_lastfm_state(token)


# Last.fm authorization state tokens with an invalid purpose are rejected.
def test_decode_invalid_lastfm_state_purpose():
    payload = {
        "sub": "1",
        "purpose": "access",
        "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
    }

    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(jwt.InvalidTokenError):
        decode_lastfm_state(token)


# Last.fm authorization state tokens with an invalid user ID are rejected.
@pytest.mark.parametrize(
    "subject",
    [
        "invalid",
        "0",
        "-1",
        "1.5",
        "",
        None,
        1,
        1.5,
        True,
    ],
)
def test_decode_invalid_lastfm_state_user_id(subject):
    payload = {
        "sub": subject,
        "purpose": "lastfm",
        "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
    }

    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(jwt.InvalidTokenError):
        decode_lastfm_state(token)


# Invalid Last.fm authorization state tokens cannot be decoded.
def test_decode_invalid_lastfm_state_token():
    with pytest.raises(jwt.InvalidTokenError):
        decode_lastfm_state("invalid-token")
