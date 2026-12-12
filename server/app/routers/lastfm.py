import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import RedirectResponse, Response
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.encryption import encrypt_session_key
from app.core.lastfm import get_auth_url, get_session
from app.core.security import get_current_user
from app.database import get_db
from app.models.lastfm_connection import LastFMConnection
from app.models.oauth_state import OAuthState
from app.models.user import User
from app.schemas.lastfm import (
    LastFMNowPlaying,
    LastFMRecentTracks,
    LastFMStatus,
    LastFMTrack,
)
from app.services.lastfm import (
    get_user_now_playing,
    make_user_lastfm_request,
)
from app.services.now_playing import sync_now_playing_metadata

# Defines the Last.fm API routes.
router = APIRouter(
    prefix="/api/lastfm",
    tags=["Last.fm"],
)


# Validates and consumes a single-use Last.fm authorization state.
def validate_lastfm_state(state: str, db: Session) -> int:
    state_hash = hashlib.sha256(state.encode("utf-8")).hexdigest()

    oauth_state = (
        db.query(OAuthState)
        .filter(OAuthState.state_hash == state_hash)
        .with_for_update()
        .first()
    )

    if oauth_state is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired Last.fm authorization state.",
        )

    now = datetime.now(timezone.utc)

    # Handles databases that return a naive datetime despite timezone=True.
    expires_at = oauth_state.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if expires_at <= now:
        db.delete(oauth_state)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired Last.fm authorization state.",
        )

    user_id = oauth_state.user_id

    # Consumes the state so it cannot be reused.
    db.delete(oauth_state)
    db.commit()

    return user_id


# Redirects the user after Last.fm authorization.
def redirect_lastfm(status_value: str) -> RedirectResponse:
    return RedirectResponse(
        url=f"{str(settings.FRONTEND_URL).rstrip('/')}/settings?lastfm={status_value}",
        status_code=status.HTTP_303_SEE_OTHER,
    )


# Returns the Last.fm authorization URL for the authenticated user.
@router.get("/connect")
def connect_lastfm(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Generates a cryptographically secure, random authorization state.
    state = secrets.token_urlsafe(32)
    state_hash = hashlib.sha256(state.encode("utf-8")).hexdigest()

    # Stores only the hashed state with a 10-minute expiration.
    oauth_state = OAuthState(
        user_id=current_user.id,
        state_hash=state_hash,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
    )

    try:
        db.add(oauth_state)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to initiate Last.fm authorization.",
        )

    callback_url = (
        f"{str(settings.BACKEND_URL).rstrip('/')}/api/lastfm/callback?state={state}"
    )

    auth_url = get_auth_url(callback_url)

    return {"auth_url": auth_url}


# Returns the authenticated user's Last.fm connection status.
@router.get("/status", response_model=LastFMStatus)
def get_lastfm_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    connection = (
        db.query(LastFMConnection)
        .filter(LastFMConnection.user_id == current_user.id)
        .first()
    )

    return LastFMStatus(
        connected=connection is not None,
        lastfm_username=(connection.lastfm_username if connection else None),
    )


# Returns the authenticated user's recently played Last.fm tracks.
@router.get("/recent-tracks", response_model=LastFMRecentTracks)
async def get_recent_tracks(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Requests recent tracks from the connected Last.fm account.
    try:
        data = await make_user_lastfm_request(
            user_id=current_user.id,
            method="user.getRecentTracks",
            db=db,
            params={"limit": "20", "extended": "1"},
        )
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to retrieve recent tracks from Last.fm.",
        ) from exc

    # Requires the user to connect a Last.fm account.
    if data is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Last.fm account is not connected.",
        )

    # Extracts and validates the recent tracks from the Last.fm response.
    recent_tracks_data = data.get("recenttracks")

    if not isinstance(recent_tracks_data, dict):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Invalid response from Last.fm.",
        )

    recent_tracks = recent_tracks_data.get("track", [])

    if not isinstance(recent_tracks, list):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Invalid response from Last.fm.",
        )

    # Validates each track in the Last.fm response.
    if not all(isinstance(track, dict) for track in recent_tracks):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Invalid response from Last.fm.",
        )

    # Validates the nested track data used by the application.
    for track in recent_tracks:
        if not isinstance(track.get("artist"), dict):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Invalid response from Last.fm.",
            )

        for field in ("album", "date"):
            value = track.get(field)

            if value is not None and not isinstance(value, dict):
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Invalid response from Last.fm.",
                )

        # Validates the track image data.
        images = track.get("image", [])

        if not isinstance(images, list) or not all(
            isinstance(image, dict) for image in images
        ):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Invalid response from Last.fm.",
            )

    # Converts the Last.fm response into the application response schema.
    tracks = [
        {
            "name": track.get("name", ""),
            "artist": track.get("artist", {}).get("#text", ""),
            "album": (track.get("album") or {}).get("#text"),
            "url": track.get("url"),
            "image": (track["image"][-1].get("#text") if track.get("image") else None),
            "played_at": (track.get("date") or {}).get("#text"),
            "uts": (track.get("date") or {}).get("uts"),
        }
        for track in recent_tracks
    ]

    return LastFMRecentTracks(tracks=tracks)


# Returns the authenticated user's currently playing Last.fm track.
@router.get(
    "/now-playing",
    response_model=LastFMNowPlaying,
)
async def get_now_playing(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Retrieves the currently playing track from the connected Last.fm account.
    try:
        track = await get_user_now_playing(
            user_id=current_user.id,
            db=db,
        )
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to retrieve currently playing track from Last.fm.",
        ) from exc

    # Requires the user to connect a Last.fm account.
    if (
        track is None
        and not db.query(LastFMConnection)
        .filter(LastFMConnection.user_id == current_user.id)
        .first()
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Last.fm account is not connected.",
        )

    # Returns an empty result when no track is currently playing.
    if track is None:
        return LastFMNowPlaying(track=None)

    artist = track.get("artist")
    album = track.get("album")
    images = track.get("image", [])

    # Validates the nested track data used by the application.
    if (
        not isinstance(artist, dict)
        or (album is not None and not isinstance(album, dict))
        or not isinstance(images, list)
        or not all(isinstance(image, dict) for image in images)
    ):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Invalid response from Last.fm.",
        )

    # Converts the Last.fm response into the application response schema.
    lastfm_track = LastFMTrack(
        name=track.get("name", ""),
        artist=artist.get("name") or artist.get("#text", ""),
        album=(album or {}).get("#text"),
        url=track.get("url"),
        image=images[-1].get("#text") if images else None,
        played_at=None,
        nowplaying=True,
    )

    metadata = await sync_now_playing_metadata(
        metadata=lastfm_track,
        db=db,
    )

    return LastFMNowPlaying(
        track=lastfm_track,
        metadata=metadata,
    )


# Disconnects the authenticated user's Last.fm account.
@router.delete("/disconnect", status_code=status.HTTP_204_NO_CONTENT)
def disconnect_lastfm(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    connection = (
        db.query(LastFMConnection)
        .filter(LastFMConnection.user_id == current_user.id)
        .first()
    )

    # Deletes the user's Last.fm connection if one exists.
    if connection:
        db.delete(connection)
        db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)


# Handles the callback after Last.fm authorization.
@router.get("/callback")
async def callback_lastfm(
    state: str,
    token: str | None = None,
    denied: str | None = None,
    db: Session = Depends(get_db),
):
    user_id = validate_lastfm_state(state, db)

    # Handles authorization declined by the user.
    if denied or not token:
        return redirect_lastfm("cancelled")

    # Exchanges the authorization token for a Last.fm session.
    try:
        lastfm_username, session_key = await get_session(token)
    except (httpx.HTTPError, ValueError):
        return redirect_lastfm("error")

    encrypted_session_key = encrypt_session_key(session_key)

    # Saves or updates the user's Last.fm connection.
    try:
        connection = (
            db.query(LastFMConnection)
            .filter(LastFMConnection.user_id == user_id)
            .first()
        )

        if connection:
            connection.lastfm_username = lastfm_username
            connection.session_key = encrypted_session_key
        else:
            connection = LastFMConnection(
                user_id=user_id,
                lastfm_username=lastfm_username,
                session_key=encrypted_session_key,
            )
            db.add(connection)

        db.commit()
    except SQLAlchemyError:
        db.rollback()
        return redirect_lastfm("error")

    # Redirects the user after successfully connecting Last.fm.
    return redirect_lastfm("connected")
