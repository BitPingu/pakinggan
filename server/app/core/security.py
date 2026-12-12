import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database import get_db
from app.models.user import User

# Selects a recommended password-hashing configuration.
password_hash = PasswordHash.recommended()

# Provides a dummy hash for consistent password verification during login.
DUMMY_PASSWORD_HASH = password_hash.hash(secrets.token_urlsafe(32))

# Extracts the bearer token from the Authorization header.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/users/login")


# Converts a plaintext password into a secure hash.
def hash_password(password: str) -> str:
    return password_hash.hash(password)


# Checks whether a submitted password matches the stored hash.
def verify_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)


# Generates a secure password-reset token and its SHA-256 hash.
def create_password_reset_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()

    return token, token_hash


# Calculates the expiration time for a password-reset token.
def get_password_reset_expiration() -> datetime:
    return datetime.now(timezone.utc) + timedelta(minutes=30)


# Hashes a submitted password-reset token for database comparison.
def hash_password_reset_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# Generates a secure refresh token and its SHA-256 hash.
def create_refresh_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(64)
    token_hash = hashlib.sha256(token.encode()).hexdigest()

    return token, token_hash


# Hashes a submitted refresh token for database comparison.
def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# Calculates the inactivity and absolute expiration times for a session.
def get_refresh_session_expirations() -> tuple[datetime, datetime]:
    now = datetime.now(timezone.utc)

    expires_at = now + timedelta(days=settings.REFRESH_SESSION_INACTIVITY_DAYS)
    absolute_expires_at = now + timedelta(days=settings.REFRESH_SESSION_ABSOLUTE_DAYS)

    return expires_at, absolute_expires_at


# Creates a signed JWT containing the user's ID, token version, and expiration.
def create_access_token(subject: str, token_version: int) -> str:
    expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": subject,
        "ver": token_version,
        "exp": expires_at,
    }

    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


# Verifies the signature, required claims, and expiration, then returns the payload.
def decode_access_token(token: str) -> dict:
    payload = jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        options={"require": ["sub", "ver", "exp"]},
    )

    subject = payload["sub"]
    token_version = payload["ver"]

    if not isinstance(subject, str) or not subject.isdecimal():
        raise jwt.InvalidTokenError("Invalid access token subject.")

    if (
        not isinstance(token_version, int)
        or isinstance(token_version, bool)
        or token_version < 0
    ):
        raise jwt.InvalidTokenError("Invalid access token version.")

    return payload


# Creates a short-lived JWT for Last.fm authorization.
def create_lastfm_state(user_id: int) -> str:
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)

    payload = {
        "sub": str(user_id),
        "purpose": "lastfm",
        "exp": expires_at,
    }

    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


# Verifies a Last.fm authorization state token and returns the user ID.
def decode_lastfm_state(token: str) -> int:
    payload = jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        options={"require": ["sub", "purpose", "exp"]},
    )

    if payload.get("purpose") != "lastfm":
        raise jwt.InvalidTokenError("Invalid Last.fm authorization state.")

    subject = payload.get("sub")

    if not isinstance(subject, str) or not subject.isdecimal():
        raise jwt.InvalidTokenError("Invalid Last.fm authorization state.")

    user_id = int(subject)

    if user_id <= 0:
        raise jwt.InvalidTokenError("Invalid Last.fm authorization state.")

    return user_id


# Identifies the authenticated user.
def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    # Validates and decodes the token.
    try:
        payload = decode_access_token(token)
        subject = payload.get("sub")

        if not isinstance(subject, str) or not subject.isdecimal():
            raise credentials_exception

        user_id = int(subject)

        if user_id <= 0:
            raise credentials_exception

        token_version = payload.get("ver")

        if (
            not isinstance(token_version, int)
            or isinstance(token_version, bool)
            or token_version < 0
        ):
            raise credentials_exception

    except (jwt.InvalidTokenError, TypeError, ValueError):
        raise credentials_exception

    db_user = db.query(User).filter(User.id == user_id).first()

    if db_user is None or db_user.token_version != token_version:
        raise credentials_exception

    # Returns the authenticated user.
    return db_user
