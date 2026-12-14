import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.email import send_password_reset_email
from app.core.rate_limit import check_rate_limit, rate_limit_dependency
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    create_access_token,
    create_password_reset_token,
    create_refresh_token,
    get_current_user,
    get_password_reset_expiration,
    get_refresh_session_expirations,
    hash_password,
    hash_password_reset_token,
    hash_refresh_token,
    verify_password,
)
from app.database import get_db
from app.models.refresh_session import RefreshSession
from app.models.user import User
from app.schemas.user import (
    AccountDeletionRequest,
    ActivityRequest,
    ActivityResponse,
    EmailChangeRequest,
    ForgotPasswordRequest,
    PasswordChangeRequest,
    PasswordResetRequest,
    PasswordResetResponse,
    PublicProfileResponse,
    PublicRecentTrackResponse,
    RefreshRequest,
    TokenResponse,
    UserCreate,
    UserLogin,
    UsernameChangeRequest,
    UserResponse,
)
from app.services.listening_history import get_recent_listening_history

# Defines the API endpoints for user registration and authentication.
router = APIRouter(prefix="/api/users", tags=["Users"])

logger = logging.getLogger(__name__)


# Revokes all active refresh sessions belonging to a user.
def revoke_user_sessions(db: Session, user_id: int) -> None:
    db.query(RefreshSession).filter(
        RefreshSession.user_id == user_id,
        RefreshSession.revoked_at.is_(None),
    ).update(
        {RefreshSession.revoked_at: datetime.now(timezone.utc)},
        synchronize_session=False,
    )


# Registers a new user account.
@router.post(
    "/",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[
        Depends(
            rate_limit_dependency(
                scope="register",
                limit=5,
                window_seconds=900,
            )
        )
    ],
)
def create_user(user: UserCreate, db: Session = Depends(get_db)):
    existing_user = (
        db.query(User)
        .filter((User.username == user.username) | (User.email == user.email))
        .first()
    )

    # Prevents registration with an existing username or email.
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email already registered.",
        )

    db_user = User(
        username=user.username,
        email=str(user.email),
        hashed_password=hash_password(user.password),
    )

    # Saves the new user to the database.
    db.add(db_user)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email already registered.",
        )

    db.refresh(db_user)

    return db_user


# Authenticates a user and creates an access token and refresh session.
@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[
        Depends(
            rate_limit_dependency(
                scope="login",
                limit=10,
                window_seconds=900,
            )
        )
    ],
)
def login(user: UserLogin, db: Session = Depends(get_db)):
    # Locks and refreshes the user record to prevent concurrent password changes.
    db_user = (
        db.query(User)
        .filter(User.username == user.username)
        .populate_existing()
        .with_for_update()
        .first()
    )

    # Verifies the submitted password against the stored or dummy hash.
    hashed_password = db_user.hashed_password if db_user else DUMMY_PASSWORD_HASH

    password_valid = verify_password(user.password, hashed_password)

    if db_user is None or not password_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Generates the access and refresh tokens.
    access_token = create_access_token(
        subject=str(db_user.id),
        token_version=db_user.token_version,
    )
    refresh_token, refresh_token_hash = create_refresh_token()

    # Creates a refresh session with inactivity and absolute expiration times.
    expires_at, absolute_expires_at = get_refresh_session_expirations()

    refresh_session = RefreshSession(
        user_id=db_user.id,
        token_hash=refresh_token_hash,
        last_activity_at=datetime.now(timezone.utc),
        expires_at=expires_at,
        absolute_expires_at=absolute_expires_at,
    )

    db.add(refresh_session)
    db.commit()

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "expires_at": expires_at,
        "absolute_expires_at": absolute_expires_at,
        "token_type": "bearer",
    }


# Renews an access token and rotates the refresh token.
@router.post("/refresh", response_model=TokenResponse)
def refresh_session(
    request: RefreshRequest,
    db: Session = Depends(get_db),
):
    token_hash = hash_refresh_token(request.refresh_token)

    # Retrieves the session owner before acquiring locks.
    user_id = (
        db.query(RefreshSession.user_id)
        .filter(RefreshSession.token_hash == token_hash)
        .scalar()
    )

    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session.",
        )

    # Locks and refreshes the user record first to maintain consistent
    # lock ordering with password changes and account deletion.
    db_user = (
        db.query(User)
        .filter(User.id == user_id)
        .populate_existing()
        .with_for_update()
        .first()
    )

    if db_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session.",
        )

    # Re-fetches and locks the session after acquiring the user lock.
    # This catches sessions that were revoked or rotated while waiting.
    session = (
        db.query(RefreshSession)
        .filter(
            RefreshSession.token_hash == token_hash,
            RefreshSession.user_id == user_id,
        )
        .populate_existing()
        .with_for_update()
        .first()
    )

    # Rejects unknown or revoked sessions.
    if session is None or session.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session.",
        )

    now = datetime.now(timezone.utc)

    # Normalizes timestamps if the database returns them without timezone information.
    expires_at = session.expires_at
    absolute_expires_at = session.absolute_expires_at

    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if absolute_expires_at.tzinfo is None:
        absolute_expires_at = absolute_expires_at.replace(tzinfo=timezone.utc)

    # Rejects sessions that have exceeded either expiration limit.
    if expires_at <= now or absolute_expires_at <= now:
        session.revoked_at = now
        db.commit()

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session.",
        )

    # Generates a new access token and rotates the refresh token.
    access_token = create_access_token(
        subject=str(db_user.id),
        token_version=db_user.token_version,
    )
    refresh_token, new_token_hash = create_refresh_token()

    session.token_hash = new_token_hash
    db.commit()

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "expires_at": expires_at,
        "absolute_expires_at": absolute_expires_at,
        "token_type": "bearer",
    }


# Logs out the current session by revoking its refresh token.
@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: RefreshRequest,
    db: Session = Depends(get_db),
):
    token_hash = hash_refresh_token(request.refresh_token)

    # Retrieves the session ID and owner before acquiring locks.
    session_info = (
        db.query(RefreshSession.id, RefreshSession.user_id)
        .filter(RefreshSession.token_hash == token_hash)
        .first()
    )

    if session_info is None:
        return

    session_id, user_id = session_info

    # Locks the user first to maintain consistent lock ordering.
    db_user = (
        db.query(User)
        .filter(User.id == user_id)
        .populate_existing()
        .with_for_update()
        .first()
    )

    if db_user is None:
        return

    # Re-fetches the session by its stable ID after acquiring the user lock.
    # Its token hash may have changed during a concurrent refresh.
    session = (
        db.query(RefreshSession)
        .filter(
            RefreshSession.id == session_id,
            RefreshSession.user_id == user_id,
        )
        .populate_existing()
        .with_for_update()
        .first()
    )

    # Revokes the session if it still exists and is active.
    if session is not None and session.revoked_at is None:
        session.revoked_at = datetime.now(timezone.utc)
        db.commit()


# Sends a password-reset link without revealing whether an account exists.
@router.post("/forgot-password", response_model=PasswordResetResponse)
def forgot_password(
    request: ForgotPasswordRequest,
    db: Session = Depends(get_db),
):
    generic_response = {
        "message": (
            "If an account exists with that email, a password-reset link will be sent."
        )
    }

    # Limits password-reset requests for each email address.
    email_identifier = str(request.email).strip().lower()

    blocked, retry_after = check_rate_limit(
        identifier=email_identifier,
        scope="forgot-password-email",
        limit=3,
        window_seconds=3600,
    )

    if blocked:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many password-reset requests. Please try again later.",
            headers={"Retry-After": str(max(1, retry_after))},
        )

    # Locks the user row to serialize concurrent password-reset requests.
    db_user = (
        db.query(User)
        .filter(User.email == str(request.email))
        .populate_existing()
        .with_for_update()
        .first()
    )

    # Returns the same response when no account matches the submitted email.
    if db_user is None:
        return generic_response

    user_id = db_user.id
    email = db_user.email

    # Generates a reset token and stores only its hash and expiration.
    token, token_hash = create_password_reset_token()
    db_user.password_reset_token_hash = token_hash
    db_user.password_reset_expires_at = get_password_reset_expiration()

    # Saves the reset token before attempting email delivery.
    db.commit()

    # Builds the frontend URL containing the plaintext reset token.
    reset_url = f"{str(settings.FRONTEND_URL).rstrip('/')}/reset-password?token={token}"

    # Sends the reset email without exposing delivery failures to the requester.
    try:
        send_password_reset_email(email, reset_url)

    except Exception:
        logger.exception("Failed to send password-reset email.")

        # Re-locks the user before checking whether this request's token is active.
        try:
            cleanup_user = (
                db.query(User)
                .filter(User.id == user_id)
                .populate_existing()
                .with_for_update()
                .first()
            )

            # Clears the token only if a newer request hasn't replaced it.
            if (
                cleanup_user is not None
                and cleanup_user.password_reset_token_hash == token_hash
            ):
                cleanup_user.password_reset_token_hash = None
                cleanup_user.password_reset_expires_at = None
                db.commit()

        except Exception:
            db.rollback()
            logger.exception("Failed to clear the password-reset token.")

    return generic_response


# Resets a user's password using a valid password-reset token.
@router.post("/reset-password", response_model=PasswordResetResponse)
def reset_password(
    request: PasswordResetRequest,
    db: Session = Depends(get_db),
):
    token_hash = hash_password_reset_token(request.token)

    db_user = (
        db.query(User)
        .filter(User.password_reset_token_hash == token_hash)
        .populate_existing()
        .with_for_update()
        .first()
    )

    # Rejects invalid or expired reset tokens.
    if db_user is None or db_user.password_reset_expires_at is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password-reset token.",
        )

    expiration = db_user.password_reset_expires_at

    # Normalizes timestamps if the database returns them without timezone information.
    if expiration.tzinfo is None:
        expiration = expiration.replace(tzinfo=timezone.utc)

    if expiration <= datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password-reset token.",
        )

    # Updates the password and invalidates existing access tokens.
    db_user.hashed_password = hash_password(request.new_password)
    db_user.password_reset_token_hash = None
    db_user.password_reset_expires_at = None
    db_user.token_version += 1

    revoke_user_sessions(db, db_user.id)

    db.commit()

    return {"message": "Your password has been reset successfully."}


# Retrieves the authenticated user's profile.
@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


# Extends the current session after genuine user activity.
@router.post("/me/activity", response_model=ActivityResponse)
def record_activity(
    request: ActivityRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    token_hash = hash_refresh_token(request.refresh_token)

    # Locks and refreshes the user record first.
    db_user = (
        db.query(User)
        .filter(User.id == current_user.id)
        .populate_existing()
        .with_for_update()
        .first()
    )

    if db_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session.",
        )

    # Locks the session after acquiring the user lock.
    session = (
        db.query(RefreshSession)
        .filter(
            RefreshSession.token_hash == token_hash,
            RefreshSession.user_id == db_user.id,
        )
        .populate_existing()
        .with_for_update()
        .first()
    )

    if session is None or session.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session.",
        )

    now = datetime.now(timezone.utc)

    # Normalizes timestamps if the database returns them without timezone information.
    expires_at = session.expires_at
    absolute_expires_at = session.absolute_expires_at

    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if absolute_expires_at.tzinfo is None:
        absolute_expires_at = absolute_expires_at.replace(tzinfo=timezone.utc)

    # Prevents activity from reviving an expired session.
    if expires_at <= now or absolute_expires_at <= now:
        session.revoked_at = now
        db.commit()

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session.",
        )

    # Extends inactivity expiration without exceeding absolute expiration.
    session.last_activity_at = now
    session.expires_at = min(
        now + timedelta(days=settings.REFRESH_SESSION_INACTIVITY_DAYS),
        absolute_expires_at,
    )

    db.commit()

    return {
        "expires_at": session.expires_at,
        "absolute_expires_at": absolute_expires_at,
    }


# Deletes the authenticated user's account after verifying their password.
@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    request: AccountDeletionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Locks and refreshes the user record to prevent concurrent account changes.
    current_user = (
        db.query(User)
        .filter(User.id == current_user.id)
        .populate_existing()
        .with_for_update()
        .first()
    )

    # Rejects requests if the user account no longer exists.
    if current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session.",
        )

    # Requires the current password to confirm account ownership.
    if not verify_password(request.password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect password.",
        )

    # Deletes the account and its dependent records without affecting
    # the shared music library.
    db.delete(current_user)
    db.commit()


# Changes the authenticated user's password after verifying their current password.
@router.put("/me/password", response_model=PasswordResetResponse)
def change_password(
    request: PasswordChangeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Locks and refreshes the user record to prevent concurrent password changes.
    current_user = (
        db.query(User)
        .filter(User.id == current_user.id)
        .populate_existing()
        .with_for_update()
        .first()
    )

    # Rejects requests if the user account no longer exists.
    if current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session.",
        )

    # Verifies the current password before allowing the change.
    if not verify_password(request.current_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect password.",
        )

    # Prevents changing the password to its existing value.
    if verify_password(request.new_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from the current password.",
        )

    # Updates the password and invalidates existing access tokens.
    current_user.hashed_password = hash_password(request.new_password)
    current_user.password_reset_token_hash = None
    current_user.password_reset_expires_at = None
    current_user.token_version += 1

    revoke_user_sessions(db, current_user.id)

    db.commit()

    return {"message": "Your password has been changed successfully."}


# Changes the authenticated user's email after verifying their current password.
@router.put("/me/email", response_model=PasswordResetResponse)
def change_email(
    request: EmailChangeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Locks and refreshes the user record to prevent concurrent account changes.
    current_user = (
        db.query(User)
        .filter(User.id == current_user.id)
        .populate_existing()
        .with_for_update()
        .first()
    )

    # Rejects requests if the user account no longer exists.
    if current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session.",
        )

    # Verifies the current password before allowing the change.
    if not verify_password(request.current_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect password.",
        )

    new_email = str(request.email)

    # Prevents changing the email to its existing value.
    if new_email == current_user.email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New email must be different from the current email.",
        )

    # Prevents changing to an email already registered to another account.
    existing_user = db.query(User).filter(User.email == new_email).first()

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered.",
        )

    # Updates the email and invalidates any outstanding password-reset token.
    current_user.email = new_email
    current_user.password_reset_token_hash = None
    current_user.password_reset_expires_at = None

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered.",
        )

    return {"message": "Your email has been changed successfully."}


# Changes the authenticated user's username after verifying their current password.
@router.put("/me/username", response_model=PasswordResetResponse)
def change_username(
    request: UsernameChangeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Locks and refreshes the user record to prevent concurrent account changes.
    current_user = (
        db.query(User)
        .filter(User.id == current_user.id)
        .populate_existing()
        .with_for_update()
        .first()
    )

    # Rejects requests if the user account no longer exists.
    if current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session.",
        )

    # Verifies the current password before allowing the change.
    if not verify_password(request.current_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect password.",
        )

    new_username = request.username.strip()

    # Rejects usernames containing only whitespace.
    if not new_username:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Username cannot be empty.",
        )

    # Prevents changing the username to its existing value.
    if new_username == current_user.username:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New username must be different from the current username.",
        )

    # Prevents changing to a username already registered to another account.
    existing_user = db.query(User).filter(User.username == new_username).first()

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username already registered.",
        )

    # Updates the username without invalidating the current session.
    current_user.username = new_username

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username already registered.",
        )

    return {"message": "Your username has been changed successfully."}


# Retrieves a user's public music profile by username.
@router.get("/{username}", response_model=PublicProfileResponse)
def get_public_profile(username: str, db: Session = Depends(get_db)):
    # Retrieves the user associated with the requested username.
    user = db.query(User).filter(User.username == username).first()

    # Returns a 404 response if the user does not exist.
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Public profile not found.",
        )

    # Retrieves the user's five most recently played tracks.
    recent_history = get_recent_listening_history(
        db=db,
        user_id=user.id,
    )

    # Converts listening-history records into public profile track responses.
    recent_tracks = [
        PublicRecentTrackResponse(
            title=history.track.title,
            artist=history.track.artist.name,
            album=history.track.album.title if history.track.album else None,
            album_image_url=(
                history.track.album.image_url if history.track.album else None
            ),
            artist_image_url=history.track.artist.image_url,
            played_at=history.played_at,
        )
        for history in recent_history
    ]

    # Returns only the information intended to be publicly visible.
    return PublicProfileResponse(
        username=user.username,
        recent_tracks=recent_tracks,
    )
