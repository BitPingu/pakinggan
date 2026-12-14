import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.models.lastfm_connection import LastFMConnection
from app.models.oauth_state import OAuthState
from app.schemas.album import AlbumResponse
from app.schemas.artist import ArtistResponse
from app.schemas.lastfm import LastFMTrack, NowPlayingMetadata
from app.schemas.track import TrackResponse


# Creates a valid, database-backed Last.fm authorization state.
def create_oauth_state(user_id: int, db_session) -> str:
    state = secrets.token_urlsafe(32)

    oauth_state = OAuthState(
        user_id=user_id,
        state_hash=hashlib.sha256(state.encode("utf-8")).hexdigest(),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
    )

    db_session.add(oauth_state)
    db_session.commit()

    return state


# Authenticated users can initiate Last.fm authorization.
def test_connect_lastfm(client, user, db_session):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    with patch(
        "app.routers.lastfm.get_auth_url",
        return_value="https://www.last.fm/api/auth/?mocked",
    ) as mock_auth_url:
        response = client.get(
            "/api/lastfm/connect",
            headers={"Authorization": f"Bearer {token}"},
            follow_redirects=False,
        )

    assert response.status_code == 200
    assert response.json() == {"auth_url": "https://www.last.fm/api/auth/?mocked"}

    callback_url = mock_auth_url.call_args.args[0]

    expected_callback_url = (
        f"{str(settings.BACKEND_URL).rstrip('/')}/api/lastfm/callback?state="
    )
    assert callback_url.startswith(expected_callback_url)

    # Verifies that the authorization state is stored as a hash.
    state = callback_url.split("state=", 1)[1]
    state_hash = hashlib.sha256(state.encode("utf-8")).hexdigest()

    oauth_state = (
        db_session.query(OAuthState).filter(OAuthState.state_hash == state_hash).first()
    )

    assert oauth_state is not None
    assert oauth_state.user_id == user["id"]
    assert oauth_state.state_hash != state
    assert oauth_state.expires_at is not None


# Unauthenticated users cannot connect a Last.fm account.
def test_connect_lastfm_unauthenticated(client):
    response = client.get(
        "/api/lastfm/connect",
        follow_redirects=False,
    )

    assert response.status_code == 401


# Callback requests without a state parameter are rejected.
def test_callback_lastfm_missing_state(client):
    response = client.get(
        "/api/lastfm/callback",
        params={"token": "mock-token"},
        follow_redirects=False,
    )

    assert response.status_code == 422


# Callback requests with an unknown state are rejected.
def test_callback_lastfm_invalid_state(client):
    response = client.get(
        "/api/lastfm/callback",
        params={
            "state": "invalid-state",
            "token": "mock-token",
        },
        follow_redirects=False,
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Invalid or expired Last.fm authorization state."
    )


# Expired authorization states are rejected and deleted.
def test_callback_lastfm_expired_state(client, user, db_session):
    state = secrets.token_urlsafe(32)

    oauth_state = OAuthState(
        user_id=user["id"],
        state_hash=hashlib.sha256(state.encode("utf-8")).hexdigest(),
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
    )

    db_session.add(oauth_state)
    db_session.commit()

    response = client.get(
        "/api/lastfm/callback",
        params={
            "state": state,
            "token": "mock-token",
        },
        follow_redirects=False,
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Invalid or expired Last.fm authorization state."
    )

    assert (
        db_session.query(OAuthState)
        .filter(OAuthState.state_hash == oauth_state.state_hash)
        .first()
        is None
    )


# Authorization states can only be used once.
def test_callback_lastfm_state_cannot_be_reused(client, user, db_session):
    state = create_oauth_state(user["id"], db_session)

    first_response = client.get(
        "/api/lastfm/callback",
        params={
            "state": state,
            "denied": "1",
        },
        follow_redirects=False,
    )

    assert first_response.status_code == 303
    assert first_response.headers["location"].endswith("/settings?lastfm=cancelled")

    second_response = client.get(
        "/api/lastfm/callback",
        params={
            "state": state,
            "denied": "1",
        },
        follow_redirects=False,
    )

    assert second_response.status_code == 400
    assert second_response.json()["detail"] == (
        "Invalid or expired Last.fm authorization state."
    )


# Authorization declined by the user redirects to the frontend.
def test_callback_lastfm_authorization_cancelled(
    client,
    user,
    db_session,
):
    state = create_oauth_state(user["id"], db_session)

    response = client.get(
        "/api/lastfm/callback",
        params={
            "state": state,
            "denied": "1",
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"].endswith("/settings?lastfm=cancelled")


# Missing authorization tokens are treated as cancelled requests.
def test_callback_lastfm_missing_token(client, user, db_session):
    state = create_oauth_state(user["id"], db_session)

    response = client.get(
        "/api/lastfm/callback",
        params={"state": state},
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"].endswith("/settings?lastfm=cancelled")


# Last.fm API failures redirect the user to the frontend with an error.
@patch(
    "app.routers.lastfm.get_session",
    new_callable=AsyncMock,
    side_effect=ValueError("Last.fm API request failed."),
)
def test_callback_lastfm_api_error(
    mock_get_session,
    client,
    user,
    db_session,
):
    state = create_oauth_state(user["id"], db_session)

    response = client.get(
        "/api/lastfm/callback",
        params={
            "state": state,
            "token": "mock-token",
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"].endswith("/settings?lastfm=error")

    mock_get_session.assert_awaited_once_with("mock-token")


# A successful callback creates a new Last.fm connection.
@patch(
    "app.routers.lastfm.encrypt_session_key",
    return_value="encrypted-session-key",
)
@patch(
    "app.routers.lastfm.get_session",
    new_callable=AsyncMock,
    return_value=("radiohead_fan", "mock-session-key"),
)
def test_callback_lastfm_create_connection(
    mock_get_session,
    mock_encrypt,
    client,
    user,
    db_session,
):
    state = create_oauth_state(user["id"], db_session)

    response = client.get(
        "/api/lastfm/callback",
        params={
            "state": state,
            "token": "mock-token",
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"].endswith("/settings?lastfm=connected")

    # Verifies that the Last.fm connection was saved.
    connection = (
        db_session.query(LastFMConnection)
        .filter(LastFMConnection.user_id == user["id"])
        .first()
    )

    assert connection is not None
    assert connection.lastfm_username == "radiohead_fan"
    assert connection.session_key == "encrypted-session-key"

    mock_get_session.assert_awaited_once_with("mock-token")
    mock_encrypt.assert_called_once_with("mock-session-key")


# A successful callback updates an existing Last.fm connection.
@patch(
    "app.routers.lastfm.encrypt_session_key",
    return_value="new-encrypted-session-key",
)
@patch(
    "app.routers.lastfm.get_session",
    new_callable=AsyncMock,
    return_value=("new_username", "new-session-key"),
)
def test_callback_lastfm_update_connection(
    mock_get_session,
    mock_encrypt,
    client,
    user,
    db_session,
):
    # Creates an existing Last.fm connection.
    connection = LastFMConnection(
        user_id=user["id"],
        lastfm_username="old_username",
        session_key="old-encrypted-session-key",
    )

    db_session.add(connection)
    db_session.commit()

    state = create_oauth_state(user["id"], db_session)

    response = client.get(
        "/api/lastfm/callback",
        params={
            "state": state,
            "token": "mock-token",
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"].endswith("/settings?lastfm=connected")

    # Verifies that the existing connection was updated.
    db_session.refresh(connection)

    assert connection.lastfm_username == "new_username"
    assert connection.session_key == "new-encrypted-session-key"

    mock_get_session.assert_awaited_once_with("mock-token")
    mock_encrypt.assert_called_once_with("new-session-key")


# Database failures roll back the transaction and redirect with an error.
@patch(
    "app.routers.lastfm.encrypt_session_key",
    return_value="encrypted-session-key",
)
@patch(
    "app.routers.lastfm.get_session",
    new_callable=AsyncMock,
    return_value=("radiohead_fan", "mock-session-key"),
)
def test_callback_lastfm_database_error(
    mock_get_session,
    mock_encrypt,
    client,
    user,
    db_session,
):
    state = create_oauth_state(user["id"], db_session)

    # Allows the state-consumption commit, then fails the connection commit.
    original_commit = db_session.commit
    commit_count = 0

    def fail_connection_commit():
        nonlocal commit_count
        commit_count += 1

        if commit_count == 2:
            raise SQLAlchemyError("Database error")

        original_commit()

    with patch.object(
        db_session,
        "commit",
        side_effect=fail_connection_commit,
    ):
        response = client.get(
            "/api/lastfm/callback",
            params={
                "state": state,
                "token": "mock-token",
            },
            follow_redirects=False,
        )

    assert response.status_code == 303
    assert response.headers["location"].endswith("/settings?lastfm=error")

    mock_get_session.assert_awaited_once_with("mock-token")
    mock_encrypt.assert_called_once_with("mock-session-key")


# Network failures redirect the user to the frontend with an error.
@patch(
    "app.routers.lastfm.get_session",
    new_callable=AsyncMock,
    side_effect=httpx.ConnectError("Connection failed."),
)
def test_callback_lastfm_connection_error(
    mock_get_session,
    client,
    user,
    db_session,
):
    state = create_oauth_state(user["id"], db_session)

    response = client.get(
        "/api/lastfm/callback",
        params={
            "state": state,
            "token": "mock-token",
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"].endswith("/settings?lastfm=error")

    mock_get_session.assert_awaited_once_with("mock-token")


# Authenticated users without a Last.fm connection receive a disconnected status.
def test_get_lastfm_status_disconnected(client, user):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.get(
        "/api/lastfm/status",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "connected": False,
        "lastfm_username": None,
    }


# Authenticated users with a Last.fm connection receive a connected status.
def test_get_lastfm_status_connected(client, user, db_session):
    connection = LastFMConnection(
        user_id=user["id"],
        lastfm_username="radiohead_fan",
        session_key="encrypted-session-key",
    )

    db_session.add(connection)
    db_session.commit()

    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.get(
        "/api/lastfm/status",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "connected": True,
        "lastfm_username": "radiohead_fan",
    }


# Unauthenticated users cannot retrieve their Last.fm connection status.
def test_get_lastfm_status_unauthenticated(client):
    response = client.get("/api/lastfm/status")

    assert response.status_code == 401


# Authenticated users can disconnect their Last.fm account.
def test_disconnect_lastfm(client, user, db_session):
    connection = LastFMConnection(
        user_id=user["id"],
        lastfm_username="radiohead_fan",
        session_key="encrypted-session-key",
    )

    db_session.add(connection)
    db_session.commit()

    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.delete(
        "/api/lastfm/disconnect",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 204
    assert response.content == b""

    assert (
        db_session.query(LastFMConnection)
        .filter(LastFMConnection.user_id == user["id"])
        .first()
        is None
    )


# Users can disconnect even when no Last.fm connection exists.
def test_disconnect_lastfm_already_disconnected(client, user):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.delete(
        "/api/lastfm/disconnect",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 204
    assert response.content == b""


# Unauthenticated users cannot disconnect a Last.fm account.
def test_disconnect_lastfm_unauthenticated(client):
    response = client.delete("/api/lastfm/disconnect")

    assert response.status_code == 401


# Authenticated users can retrieve their recently played Last.fm tracks.
@patch(
    "app.routers.lastfm.make_user_lastfm_request",
    new_callable=AsyncMock,
)
def test_get_recent_tracks(mock_lastfm_request, client, user):
    mock_lastfm_request.return_value = {
        "recenttracks": {
            "track": [
                {
                    "name": "Paranoid Android",
                    "artist": {"#text": "Radiohead"},
                    "album": {"#text": "OK Computer"},
                    "url": "https://www.last.fm/music/Radiohead/_/Paranoid+Android",
                    "image": [
                        {"#text": "small-image-url"},
                        {"#text": "large-image-url"},
                    ],
                    "date": {"#text": "22 Nov 2026, 12:00"},
                }
            ]
        }
    }

    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.get(
        "/api/lastfm/recent-tracks",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "tracks": [
            {
                "name": "Paranoid Android",
                "artist": "Radiohead",
                "album": "OK Computer",
                "url": "https://www.last.fm/music/Radiohead/_/Paranoid+Android",
                "image": "large-image-url",
                "played_at": "22 Nov 2026, 12:00",
                "nowplaying": False,
            }
        ]
    }

    mock_lastfm_request.assert_awaited_once_with(
        user_id=user["id"],
        method="user.getRecentTracks",
        db=mock_lastfm_request.call_args.kwargs["db"],
        params={"limit": "20", "extended": "1"},
    )


# Users without a Last.fm connection cannot retrieve recent tracks.
@patch(
    "app.routers.lastfm.make_user_lastfm_request",
    new_callable=AsyncMock,
    return_value=None,
)
def test_get_recent_tracks_not_connected(mock_lastfm_request, client, user):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.get(
        "/api/lastfm/recent-tracks",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Last.fm account is not connected."

    mock_lastfm_request.assert_awaited_once()


# Last.fm API errors return a bad gateway response.
@patch(
    "app.routers.lastfm.make_user_lastfm_request",
    new_callable=AsyncMock,
    side_effect=ValueError("Last.fm API request failed."),
)
def test_get_recent_tracks_api_error(mock_lastfm_request, client, user):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.get(
        "/api/lastfm/recent-tracks",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "Unable to retrieve recent tracks from Last.fm."
    )

    mock_lastfm_request.assert_awaited_once()


# Network failures return a bad gateway response.
@patch(
    "app.routers.lastfm.make_user_lastfm_request",
    new_callable=AsyncMock,
    side_effect=httpx.ConnectError("Connection failed."),
)
def test_get_recent_tracks_connection_error(
    mock_lastfm_request,
    client,
    user,
):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.get(
        "/api/lastfm/recent-tracks",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "Unable to retrieve recent tracks from Last.fm."
    )

    mock_lastfm_request.assert_awaited_once()


# Invalid Last.fm response structures return a bad gateway response.
@pytest.mark.parametrize(
    "api_response",
    [
        {},
        {"recenttracks": []},
        {"recenttracks": {"track": {}}},
        {"recenttracks": {"track": ["invalid-track"]}},
        {"recenttracks": {"track": [{"artist": "Radiohead"}]}},
        {"recenttracks": {"track": [{"artist": {}, "image": "invalid-image"}]}},
    ],
)
@patch(
    "app.routers.lastfm.make_user_lastfm_request",
    new_callable=AsyncMock,
)
def test_get_recent_tracks_invalid_response(
    mock_lastfm_request,
    client,
    user,
    api_response,
):
    mock_lastfm_request.return_value = api_response

    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.get(
        "/api/lastfm/recent-tracks",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 502
    assert response.json()["detail"] == "Invalid response from Last.fm."

    mock_lastfm_request.assert_awaited_once()


# Users with no recent tracks receive an empty track list.
@patch(
    "app.routers.lastfm.make_user_lastfm_request",
    new_callable=AsyncMock,
    return_value={"recenttracks": {"track": []}},
)
def test_get_recent_tracks_empty(mock_lastfm_request, client, user):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.get(
        "/api/lastfm/recent-tracks",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json() == {"tracks": []}

    mock_lastfm_request.assert_awaited_once()


# Unauthenticated users cannot retrieve recent tracks.
def test_get_recent_tracks_unauthenticated(client):
    response = client.get("/api/lastfm/recent-tracks")

    assert response.status_code == 401


# Authenticated users can retrieve their currently playing Last.fm track.
@patch(
    "app.routers.lastfm.sync_now_playing_metadata",
    new_callable=AsyncMock,
)
@patch(
    "app.routers.lastfm.get_user_now_playing",
    new_callable=AsyncMock,
)
def test_get_now_playing(
    mock_get_now_playing,
    mock_sync_metadata,
    client,
    user,
):
    mock_get_now_playing.return_value = {
        "name": "Paranoid Android",
        "artist": {"#text": "Radiohead"},
        "album": {"#text": "OK Computer"},
        "url": "https://www.last.fm/music/Radiohead/_/Paranoid+Android",
        "image": [
            {"#text": "small-image-url"},
            {"#text": "large-image-url"},
        ],
        "@attr": {"nowplaying": "true"},
    }

    mock_sync_metadata.return_value = NowPlayingMetadata(
        artist=ArtistResponse(
            id=1,
            name="Radiohead",
        ),
        album=AlbumResponse(
            id=1,
            title="OK Computer",
            artist_id=1,
        ),
        track=TrackResponse(
            id=1,
            title="Paranoid Android",
            duration=None,
            artist_id=1,
            album_id=1,
        ),
    )

    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.get(
        "/api/lastfm/now-playing",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "track": {
            "name": "Paranoid Android",
            "artist": "Radiohead",
            "album": "OK Computer",
            "url": "https://www.last.fm/music/Radiohead/_/Paranoid+Android",
            "image": "large-image-url",
            "played_at": None,
            "nowplaying": True,
        },
        "metadata": {
            "artist": {
                "id": 1,
                "name": "Radiohead",
                "biography": None,
                "image_url": None,
                "genres": [],
            },
            "album": {
                "id": 1,
                "title": "OK Computer",
                "artist_id": 1,
                "release_date": None,
                "image_url": None,
                "genres": [],
            },
            "track": {
                "id": 1,
                "title": "Paranoid Android",
                "duration": None,
                "artist_id": 1,
                "album_id": 1,
                "description": None,
                "genres": [],
            },
        },
    }

    mock_get_now_playing.assert_awaited_once_with(
        user_id=user["id"],
        db=mock_get_now_playing.call_args.kwargs["db"],
    )

    mock_sync_metadata.assert_awaited_once_with(
        metadata=LastFMTrack(
            name="Paranoid Android",
            artist="Radiohead",
            album="OK Computer",
            url="https://www.last.fm/music/Radiohead/_/Paranoid+Android",
            image="large-image-url",
            played_at=None,
            nowplaying=True,
        ),
        db=mock_get_now_playing.call_args.kwargs["db"],
    )


# Users with no currently playing track receive an empty result.
@patch(
    "app.routers.lastfm.get_user_now_playing",
    new_callable=AsyncMock,
    return_value=None,
)
def test_get_now_playing_empty(
    mock_get_now_playing,
    client,
    user,
    db_session,
):
    connection = LastFMConnection(
        user_id=user["id"],
        lastfm_username="radiohead_fan",
        session_key="encrypted-session-key",
    )

    db_session.add(connection)
    db_session.commit()

    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.get(
        "/api/lastfm/now-playing",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "track": None,
        "metadata": None,
    }

    mock_get_now_playing.assert_awaited_once()


# Users without a Last.fm connection cannot retrieve Now Playing.
@patch(
    "app.routers.lastfm.get_user_now_playing",
    new_callable=AsyncMock,
    return_value=None,
)
def test_get_now_playing_not_connected(mock_get_now_playing, client, user):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.get(
        "/api/lastfm/now-playing",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Last.fm account is not connected."

    mock_get_now_playing.assert_awaited_once()


# Last.fm API errors return a bad gateway response.
@patch(
    "app.routers.lastfm.get_user_now_playing",
    new_callable=AsyncMock,
    side_effect=ValueError("Last.fm API request failed."),
)
def test_get_now_playing_api_error(mock_get_now_playing, client, user):
    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.get(
        "/api/lastfm/now-playing",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "Unable to retrieve currently playing track from Last.fm."
    )

    mock_get_now_playing.assert_awaited_once()


# Invalid Last.fm track structures return a bad gateway response.
@pytest.mark.parametrize(
    "track",
    [
        {"artist": "Radiohead"},
        {"artist": None},
        {"artist": {}, "album": "OK Computer"},
        {"artist": {}, "image": "invalid-image"},
        {"artist": {}, "image": ["invalid-image"]},
    ],
)
@patch(
    "app.routers.lastfm.get_user_now_playing",
    new_callable=AsyncMock,
)
def test_get_now_playing_invalid_response(
    mock_get_now_playing,
    client,
    user,
    track,
):
    mock_get_now_playing.return_value = track

    login_response = client.post(
        "/api/users/login",
        json={
            "username": user["username"],
            "password": "securepassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.get(
        "/api/lastfm/now-playing",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 502
    assert response.json()["detail"] == "Invalid response from Last.fm."

    mock_get_now_playing.assert_awaited_once()


# Unauthenticated users cannot retrieve Now Playing.
def test_get_now_playing_unauthenticated(client):
    response = client.get("/api/lastfm/now-playing")

    assert response.status_code == 401
