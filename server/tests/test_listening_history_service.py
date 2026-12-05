from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest

from app.models.album import Album
from app.models.artist import Artist
from app.models.listening_history import ListeningHistory
from app.models.track import Track
from app.services.listening_history import (
    parse_lastfm_timestamp,
    sync_listening_history,
)
from app.services.metadata_sync import (
    apply_stale_metadata,
    fetch_stale_metadata,
    get_metadata_sync_status,
    sync_track_metadata_if_needed,
)


# Provides a mock Last.fm connection for listening-history service tests.
@pytest.fixture(autouse=True)
def mock_lastfm_connection():
    with patch(
        "app.services.listening_history.get_user_lastfm_connection",
        return_value=(None, "test-session-key"),
    ):
        yield


# Converts a Last.fm Unix timestamp into a UTC datetime.
def test_parse_lastfm_timestamp_returns_utc_datetime():
    result = parse_lastfm_timestamp("1795622400")

    assert result == datetime(2026, 11, 25, 16, 0, tzinfo=timezone.utc)
    assert result.tzinfo == timezone.utc


# Raises ValueError when the timestamp is not a valid Unix timestamp.
def test_parse_lastfm_timestamp_raises_value_error_for_invalid_timestamp():
    with pytest.raises(ValueError):
        parse_lastfm_timestamp("invalid")


# Raises ValueError when the timestamp is empty.
def test_parse_lastfm_timestamp_raises_value_error_for_empty_timestamp():
    with pytest.raises(ValueError):
        parse_lastfm_timestamp("")


# Imports a recently played track into listening history.
async def test_sync_listening_history_imports_tracks(db_session, user, track):
    lastfm_response = {
        "recenttracks": {
            "track": [
                {
                    "name": "Test Track",
                    "artist": {"#text": "Test Artist"},
                    "album": {"#text": "Test Album"},
                    "date": {"uts": "1795622400"},
                }
            ]
        }
    }

    with (
        patch(
            "app.services.listening_history.authenticated_api_request",
            new_callable=AsyncMock,
            return_value=lastfm_response,
        ),
        patch(
            "app.services.listening_history.resolve_track_metadata",
            return_value=(
                None,
                None,
                db_session.get(Track, track["id"]),
            ),
        ),
    ):
        result = await sync_listening_history(db_session, user["id"])

    history = (
        db_session.query(ListeningHistory)
        .filter(ListeningHistory.user_id == user["id"])
        .all()
    )

    assert result == 1
    assert len(history) == 1
    assert history[0].track_id == track["id"]
    assert history[0].played_at == datetime(2026, 11, 25, 16, 0, tzinfo=timezone.utc)


# Skips tracks that are currently playing.
async def test_sync_listening_history_skips_now_playing_tracks(db_session, user):
    lastfm_response = {
        "recenttracks": {
            "track": [
                {
                    "name": "Test Track",
                    "artist": {"#text": "Test Artist"},
                    "album": {"#text": "Test Album"},
                    "@attr": {"nowplaying": "true"},
                }
            ]
        }
    }

    with (
        patch(
            "app.services.listening_history.authenticated_api_request",
            new_callable=AsyncMock,
            return_value=lastfm_response,
        ),
        patch("app.services.listening_history.resolve_track_metadata") as mock_resolve,
    ):
        result = await sync_listening_history(db_session, user["id"])

    mock_resolve.assert_not_called()

    history = (
        db_session.query(ListeningHistory)
        .filter(ListeningHistory.user_id == user["id"])
        .all()
    )

    assert result == 0
    assert len(history) == 0


# Returns zero when the Last.fm request returns no response.
async def test_sync_listening_history_returns_zero_without_response(db_session, user):
    with patch(
        "app.services.listening_history.authenticated_api_request",
        new_callable=AsyncMock,
        return_value=None,
    ) as mock_request:
        result = await sync_listening_history(db_session, user["id"])

    mock_request.assert_awaited_once()

    history = (
        db_session.query(ListeningHistory)
        .filter(ListeningHistory.user_id == user["id"])
        .all()
    )

    assert result == 0
    assert len(history) == 0


# Normalizes a single track response into a list.
async def test_sync_listening_history_handles_single_track(db_session, user, track):
    lastfm_response = {
        "recenttracks": {
            "track": {
                "name": "Test Track",
                "artist": {"#text": "Test Artist"},
                "album": {"#text": "Test Album"},
                "date": {"uts": "1795622400"},
            }
        }
    }

    with (
        patch(
            "app.services.listening_history.authenticated_api_request",
            new_callable=AsyncMock,
            return_value=lastfm_response,
        ),
        patch(
            "app.services.listening_history.resolve_track_metadata",
            return_value=(
                None,
                None,
                db_session.get(Track, track["id"]),
            ),
        ),
    ):
        result = await sync_listening_history(db_session, user["id"])

    history = (
        db_session.query(ListeningHistory)
        .filter(ListeningHistory.user_id == user["id"])
        .all()
    )

    assert result == 1
    assert len(history) == 1
    assert history[0].track_id == track["id"]


# Skips tracks that do not have a listening timestamp.
async def test_sync_listening_history_skips_tracks_without_timestamp(db_session, user):
    lastfm_response = {
        "recenttracks": {
            "track": [
                {
                    "name": "Test Track",
                    "artist": {"#text": "Test Artist"},
                    "album": {"#text": "Test Album"},
                    "date": {},
                }
            ]
        }
    }

    with (
        patch(
            "app.services.listening_history.authenticated_api_request",
            new_callable=AsyncMock,
            return_value=lastfm_response,
        ),
        patch("app.services.listening_history.resolve_track_metadata") as mock_resolve,
    ):
        result = await sync_listening_history(db_session, user["id"])

    mock_resolve.assert_not_called()

    history = (
        db_session.query(ListeningHistory)
        .filter(ListeningHistory.user_id == user["id"])
        .all()
    )

    assert result == 0
    assert len(history) == 0


# Imports multiple recently played tracks into listening history.
async def test_sync_listening_history_imports_multiple_tracks(db_session, user, track):
    lastfm_response = {
        "recenttracks": {
            "track": [
                {
                    "name": "Test Track 1",
                    "artist": {"#text": "Test Artist"},
                    "album": {"#text": "Test Album"},
                    "date": {"uts": "1795622400"},
                },
                {
                    "name": "Test Track 2",
                    "artist": {"#text": "Test Artist"},
                    "album": {"#text": "Test Album"},
                    "date": {"uts": "1795622460"},
                },
            ]
        }
    }

    with (
        patch(
            "app.services.listening_history.authenticated_api_request",
            new_callable=AsyncMock,
            return_value=lastfm_response,
        ),
        patch(
            "app.services.listening_history.resolve_track_metadata",
            return_value=(
                None,
                None,
                db_session.get(Track, track["id"]),
            ),
        ) as mock_resolve,
    ):
        result = await sync_listening_history(db_session, user["id"])

    history = (
        db_session.query(ListeningHistory)
        .filter(ListeningHistory.user_id == user["id"])
        .all()
    )

    assert result == 2
    assert len(history) == 2
    assert mock_resolve.call_count == 2
    assert all(entry.track_id == track["id"] for entry in history)


# Skips tracks that have an empty listening timestamp.
async def test_sync_listening_history_skips_tracks_with_empty_timestamp(
    db_session, user
):
    lastfm_response = {
        "recenttracks": {
            "track": [
                {
                    "name": "Test Track",
                    "artist": {"#text": "Test Artist"},
                    "album": {"#text": "Test Album"},
                    "date": {"uts": ""},
                }
            ]
        }
    }

    with (
        patch(
            "app.services.listening_history.authenticated_api_request",
            new_callable=AsyncMock,
            return_value=lastfm_response,
        ),
        patch("app.services.listening_history.resolve_track_metadata") as mock_resolve,
    ):
        result = await sync_listening_history(db_session, user["id"])

    mock_resolve.assert_not_called()

    history = (
        db_session.query(ListeningHistory)
        .filter(ListeningHistory.user_id == user["id"])
        .all()
    )

    assert result == 0
    assert len(history) == 0


# Requests the user's 20 most recently played tracks from Last.fm.
async def test_sync_listening_history_uses_correct_request_parameters(db_session, user):
    with patch(
        "app.services.listening_history.authenticated_api_request",
        new_callable=AsyncMock,
        return_value=None,
    ) as mock_request:
        await sync_listening_history(db_session, user["id"])

    mock_request.assert_awaited_once_with(
        session_key="test-session-key",
        method="user.getRecentTracks",
        params={
            "limit": "20",
            "page": "1",
        },
    )


# Requests the specified page of recently played tracks from Last.fm.
async def test_sync_listening_history_uses_specified_page(db_session, user):
    with patch(
        "app.services.listening_history.authenticated_api_request",
        new_callable=AsyncMock,
        return_value=None,
    ) as mock_request:
        await sync_listening_history(db_session, user["id"], page=2)

    mock_request.assert_awaited_once_with(
        session_key="test-session-key",
        method="user.getRecentTracks",
        params={
            "limit": "20",
            "page": "2",
        },
    )


# Returns zero when Last.fm returns an empty track list.
async def test_sync_listening_history_handles_empty_track_list(db_session, user):
    lastfm_response = {"recenttracks": {"track": []}}

    with (
        patch(
            "app.services.listening_history.authenticated_api_request",
            new_callable=AsyncMock,
            return_value=lastfm_response,
        ),
        patch("app.services.listening_history.resolve_track_metadata") as mock_resolve,
    ):
        result = await sync_listening_history(db_session, user["id"])

    mock_resolve.assert_not_called()

    history = (
        db_session.query(ListeningHistory)
        .filter(ListeningHistory.user_id == user["id"])
        .all()
    )

    assert result == 0
    assert len(history) == 0


# Skips plays that have already been imported.
async def test_sync_listening_history_skips_duplicate_plays(db_session, user, track):
    played_at = datetime(2026, 11, 25, 16, 0, tzinfo=timezone.utc)

    # Creates an existing listening-history entry.
    existing_history = ListeningHistory(
        user_id=user["id"],
        track_id=track["id"],
        played_at=played_at,
    )

    db_session.add(existing_history)
    db_session.commit()

    lastfm_response = {
        "recenttracks": {
            "track": [
                {
                    "name": "Test Track",
                    "artist": {"#text": "Test Artist"},
                    "album": {"#text": "Test Album"},
                    "date": {"uts": "1795622400"},
                }
            ]
        }
    }

    with (
        patch(
            "app.services.listening_history.authenticated_api_request",
            new_callable=AsyncMock,
            return_value=lastfm_response,
        ),
        patch(
            "app.services.listening_history.resolve_track_metadata",
            return_value=(
                None,
                None,
                db_session.get(Track, track["id"]),
            ),
        ),
    ):
        result = await sync_listening_history(db_session, user["id"])

    history = (
        db_session.query(ListeningHistory)
        .filter(ListeningHistory.user_id == user["id"])
        .all()
    )

    assert result == 0
    assert len(history) == 1


# Returns zero when Last.fm returns invalid recent-tracks data.
@pytest.mark.parametrize("recent_tracks_data", [None, [], "invalid"])
async def test_sync_listening_history_handles_invalid_recent_tracks(
    db_session, user, recent_tracks_data
):
    lastfm_response = {"recenttracks": recent_tracks_data}

    with (
        patch(
            "app.services.listening_history.authenticated_api_request",
            new_callable=AsyncMock,
            return_value=lastfm_response,
        ),
        patch("app.services.listening_history.resolve_track_metadata") as mock_resolve,
    ):
        result = await sync_listening_history(db_session, user["id"])

    mock_resolve.assert_not_called()
    assert result == 0


# Skips malformed entries while importing valid tracks.
async def test_sync_listening_history_skips_malformed_track_entries(
    db_session, user, track
):
    lastfm_response = {
        "recenttracks": {
            "track": [
                None,
                "invalid",
                {
                    "name": "Test Track",
                    "artist": {"#text": "Test Artist"},
                    "date": {"uts": "1795622400"},
                },
            ]
        }
    }

    with (
        patch(
            "app.services.listening_history.authenticated_api_request",
            new_callable=AsyncMock,
            return_value=lastfm_response,
        ),
        patch(
            "app.services.listening_history.resolve_track_metadata",
            return_value=(
                None,
                None,
                db_session.get(Track, track["id"]),
            ),
        ) as mock_resolve,
    ):
        result = await sync_listening_history(db_session, user["id"])

    history = (
        db_session.query(ListeningHistory)
        .filter(ListeningHistory.user_id == user["id"])
        .all()
    )

    assert result == 1
    assert len(history) == 1
    mock_resolve.assert_called_once()


# Skips tracks with non-numeric listening timestamps.
@pytest.mark.parametrize("timestamp", ["invalid", "12.5", "abc123"])
async def test_sync_listening_history_skips_invalid_timestamps(
    db_session, user, timestamp
):
    lastfm_response = {
        "recenttracks": {
            "track": [
                {
                    "name": "Test Track",
                    "artist": {"#text": "Test Artist"},
                    "date": {"uts": timestamp},
                }
            ]
        }
    }

    with (
        patch(
            "app.services.listening_history.authenticated_api_request",
            new_callable=AsyncMock,
            return_value=lastfm_response,
        ),
        patch("app.services.listening_history.resolve_track_metadata") as mock_resolve,
    ):
        result = await sync_listening_history(db_session, user["id"])

    mock_resolve.assert_not_called()
    assert result == 0


# Skips tracks with missing or invalid track and artist names.
@pytest.mark.parametrize(
    ("track_name", "artist"),
    [
        (None, {"#text": "Test Artist"}),
        ("", {"#text": "Test Artist"}),
        ("   ", {"#text": "Test Artist"}),
        ("Test Track", None),
        ("Test Track", "Test Artist"),
        ("Test Track", {"#text": ""}),
        ("Test Track", {"#text": "   "}),
    ],
)
async def test_sync_listening_history_skips_invalid_track_metadata(
    db_session, user, track_name, artist
):
    lastfm_response = {
        "recenttracks": {
            "track": [
                {
                    "name": track_name,
                    "artist": artist,
                    "date": {"uts": "1795622400"},
                }
            ]
        }
    }

    with (
        patch(
            "app.services.listening_history.authenticated_api_request",
            new_callable=AsyncMock,
            return_value=lastfm_response,
        ),
        patch("app.services.listening_history.resolve_track_metadata") as mock_resolve,
    ):
        result = await sync_listening_history(db_session, user["id"])

    mock_resolve.assert_not_called()
    assert result == 0


# Skips tracks with malformed date and artist structures.
@pytest.mark.parametrize(
    ("artist", "date"),
    [
        ("invalid", {"uts": "1795622400"}),
        ({"#text": "Test Artist"}, None),
        ({"#text": "Test Artist"}, "invalid"),
        ({"#text": "Test Artist"}, []),
    ],
)
async def test_sync_listening_history_skips_malformed_nested_data(
    db_session, user, artist, date
):
    lastfm_response = {
        "recenttracks": {
            "track": [
                {
                    "name": "Test Track",
                    "artist": artist,
                    "date": date,
                }
            ]
        }
    }

    with (
        patch(
            "app.services.listening_history.authenticated_api_request",
            new_callable=AsyncMock,
            return_value=lastfm_response,
        ),
        patch("app.services.listening_history.resolve_track_metadata") as mock_resolve,
    ):
        result = await sync_listening_history(db_session, user["id"])

    mock_resolve.assert_not_called()
    assert result == 0


# Identifies all related entities when their metadata is stale.
def test_get_metadata_sync_status_returns_true_for_stale_metadata(artist, album, track):
    with patch(
        "app.services.metadata_sync.needs_metadata_sync",
        return_value=True,
    ):
        result = get_metadata_sync_status(artist, album, track)

    assert result == {
        "artist": True,
        "album": True,
        "track": True,
    }


# Identifies all related entities when their metadata is fresh.
def test_get_metadata_sync_status_returns_false_for_fresh_metadata(
    artist, album, track
):
    with patch(
        "app.services.metadata_sync.needs_metadata_sync",
        return_value=False,
    ):
        result = get_metadata_sync_status(artist, album, track)

    assert result == {
        "artist": False,
        "album": False,
        "track": False,
    }


# Skips entities that are unavailable.
def test_get_metadata_sync_status_handles_missing_entities():
    result = get_metadata_sync_status(None, None, None)

    assert result == {
        "artist": False,
        "album": False,
        "track": False,
    }


# Fetches metadata for all related entities marked as stale.
async def test_fetch_stale_metadata_fetches_all_stale_entities():
    status = {
        "artist": True,
        "album": True,
        "track": True,
    }

    with (
        patch(
            "app.services.metadata_sync.fetch_artist_metadata",
            new_callable=AsyncMock,
            return_value={"biography": "Artist biography"},
        ) as mock_artist,
        patch(
            "app.services.metadata_sync.fetch_album_metadata",
            new_callable=AsyncMock,
            return_value={"release_date": "2026"},
        ) as mock_album,
        patch(
            "app.services.metadata_sync.fetch_track_metadata",
            new_callable=AsyncMock,
            return_value={"description": "Track description"},
        ) as mock_track,
    ):
        result = await fetch_stale_metadata(
            "Test Artist",
            "Test Album",
            "Test Track",
            status,
        )

    mock_artist.assert_awaited_once_with("Test Artist", None)
    mock_album.assert_awaited_once_with("Test Album", "Test Artist", None)
    mock_track.assert_awaited_once_with("Test Track", "Test Artist", None)

    assert result == {
        "artist": {"biography": "Artist biography"},
        "album": {"release_date": "2026"},
        "track": {"description": "Track description"},
    }


# Fetches metadata only for entities marked as stale.
async def test_fetch_stale_metadata_fetches_only_stale_entities():
    status = {
        "artist": True,
        "album": False,
        "track": True,
    }

    with (
        patch(
            "app.services.metadata_sync.fetch_artist_metadata",
            new_callable=AsyncMock,
            return_value={"biography": "Artist biography"},
        ) as mock_artist,
        patch(
            "app.services.metadata_sync.fetch_album_metadata",
            new_callable=AsyncMock,
        ) as mock_album,
        patch(
            "app.services.metadata_sync.fetch_track_metadata",
            new_callable=AsyncMock,
            return_value={"description": "Track description"},
        ) as mock_track,
    ):
        result = await fetch_stale_metadata(
            "Test Artist",
            "Test Album",
            "Test Track",
            status,
        )

    mock_artist.assert_awaited_once_with("Test Artist", None)
    mock_album.assert_not_awaited()
    mock_track.assert_awaited_once_with("Test Track", "Test Artist", None)

    assert result == {
        "artist": {"biography": "Artist biography"},
        "track": {"description": "Track description"},
    }


# Skips album metadata fetching when the album name is unavailable.
async def test_fetch_stale_metadata_skips_missing_album_name():
    status = {
        "artist": False,
        "album": True,
        "track": False,
    }

    with patch(
        "app.services.metadata_sync.fetch_album_metadata",
        new_callable=AsyncMock,
    ) as mock_album:
        result = await fetch_stale_metadata(
            "Test Artist",
            None,
            "Test Track",
            status,
        )

    mock_album.assert_not_awaited()
    assert result == {}


# Applies fetched metadata to all related entities.
def test_apply_stale_metadata_updates_all_entities(db_session, artist, album, track):
    metadata = {
        "artist": {"biography": "Artist biography"},
        "album": {"release_date": "2026"},
        "track": {"description": "Track description"},
    }

    with (
        patch("app.services.metadata_sync.apply_artist_metadata") as mock_artist,
        patch("app.services.metadata_sync.apply_album_metadata") as mock_album,
        patch("app.services.metadata_sync.apply_track_metadata") as mock_track,
    ):
        apply_stale_metadata(artist, album, track, metadata, db_session)

    mock_artist.assert_called_once_with(artist, metadata["artist"], db_session)
    mock_album.assert_called_once_with(album, metadata["album"], db_session)
    mock_track.assert_called_once_with(track, metadata["track"], db_session)


# Applies fetched metadata only to entities included in the metadata dictionary.
def test_apply_stale_metadata_updates_only_available_metadata(
    db_session, artist, album, track
):
    metadata = {
        "artist": {"biography": "Artist biography"},
        "track": {"description": "Track description"},
    }

    with (
        patch("app.services.metadata_sync.apply_artist_metadata") as mock_artist,
        patch("app.services.metadata_sync.apply_album_metadata") as mock_album,
        patch("app.services.metadata_sync.apply_track_metadata") as mock_track,
    ):
        apply_stale_metadata(artist, album, track, metadata, db_session)

    mock_artist.assert_called_once_with(artist, metadata["artist"], db_session)
    mock_album.assert_not_called()
    mock_track.assert_called_once_with(track, metadata["track"], db_session)


# Skips entities that are unavailable.
def test_apply_stale_metadata_skips_missing_entities(db_session, track):
    metadata = {
        "artist": {"biography": "Artist biography"},
        "album": {"release_date": "2026"},
        "track": {"description": "Track description"},
    }

    with (
        patch("app.services.metadata_sync.apply_artist_metadata") as mock_artist,
        patch("app.services.metadata_sync.apply_album_metadata") as mock_album,
        patch("app.services.metadata_sync.apply_track_metadata") as mock_track,
    ):
        apply_stale_metadata(None, None, track, metadata, db_session)

    mock_artist.assert_not_called()
    mock_album.assert_not_called()
    mock_track.assert_called_once_with(track, metadata["track"], db_session)


# Synchronizes missing or stale metadata for all related entities.
async def test_sync_track_metadata_if_needed(db_session, artist, album, track):
    with (
        patch(
            "app.services.metadata_sync.needs_metadata_sync",
            return_value=True,
        ),
        patch(
            "app.services.metadata_sync.sync_artist_metadata",
            new_callable=AsyncMock,
        ) as mock_artist,
        patch(
            "app.services.metadata_sync.sync_album_metadata",
            new_callable=AsyncMock,
        ) as mock_album,
        patch(
            "app.services.metadata_sync.sync_track_metadata",
            new_callable=AsyncMock,
        ) as mock_track,
    ):
        await sync_track_metadata_if_needed(
            artist,
            album,
            track,
            db_session,
        )

    mock_artist.assert_awaited_once_with(artist, db_session)
    mock_album.assert_awaited_once_with(album, db_session)
    mock_track.assert_awaited_once_with(track, db_session)


# Skips synchronization when all related metadata is fresh.
async def test_sync_track_metadata_if_needed_skips_fresh_metadata(
    db_session, artist, album, track
):
    with (
        patch(
            "app.services.metadata_sync.needs_metadata_sync",
            return_value=False,
        ),
        patch(
            "app.services.metadata_sync.sync_artist_metadata",
            new_callable=AsyncMock,
        ) as mock_artist,
        patch(
            "app.services.metadata_sync.sync_album_metadata",
            new_callable=AsyncMock,
        ) as mock_album,
        patch(
            "app.services.metadata_sync.sync_track_metadata",
            new_callable=AsyncMock,
        ) as mock_track,
    ):
        await sync_track_metadata_if_needed(
            artist,
            album,
            track,
            db_session,
        )

    mock_artist.assert_not_awaited()
    mock_album.assert_not_awaited()
    mock_track.assert_not_awaited()


# Continues synchronization when a metadata API request fails.
async def test_sync_track_metadata_if_needed_handles_api_errors(
    db_session, artist, album, track
):
    with (
        patch(
            "app.services.metadata_sync.needs_metadata_sync",
            return_value=True,
        ),
        patch(
            "app.services.metadata_sync.sync_artist_metadata",
            new_callable=AsyncMock,
            side_effect=ValueError("Last.fm API error"),
        ) as mock_artist,
        patch(
            "app.services.metadata_sync.sync_album_metadata",
            new_callable=AsyncMock,
        ) as mock_album,
        patch(
            "app.services.metadata_sync.sync_track_metadata",
            new_callable=AsyncMock,
        ) as mock_track,
    ):
        await sync_track_metadata_if_needed(
            artist,
            album,
            track,
            db_session,
        )

    mock_artist.assert_awaited_once_with(artist, db_session)
    mock_album.assert_awaited_once_with(album, db_session)
    mock_track.assert_awaited_once_with(track, db_session)


# Synchronizes artist and track metadata when an album is unavailable.
async def test_sync_track_metadata_if_needed_without_album(db_session, artist, track):
    with (
        patch(
            "app.services.metadata_sync.needs_metadata_sync",
            return_value=True,
        ),
        patch(
            "app.services.metadata_sync.sync_artist_metadata",
            new_callable=AsyncMock,
        ) as mock_artist,
        patch(
            "app.services.metadata_sync.sync_album_metadata",
            new_callable=AsyncMock,
        ) as mock_album,
        patch(
            "app.services.metadata_sync.sync_track_metadata",
            new_callable=AsyncMock,
        ) as mock_track,
    ):
        await sync_track_metadata_if_needed(
            artist,
            None,
            track,
            db_session,
        )

    mock_artist.assert_awaited_once_with(artist, db_session)
    mock_album.assert_not_awaited()
    mock_track.assert_awaited_once_with(track, db_session)


# Imports listening history even when metadata synchronization fails.
async def test_sync_listening_history_imports_track_when_metadata_sync_fails(
    db_session, user, artist, album, track
):
    lastfm_response = {
        "recenttracks": {
            "track": [
                {
                    "name": "Test Track",
                    "artist": {"#text": "Test Artist"},
                    "album": {"#text": "Test Album"},
                    "date": {"uts": "1795622400"},
                }
            ]
        }
    }

    async def fail_metadata_fetch(*args, **kwargs):
        # Ensures the database transaction was committed before fetching metadata.
        assert mock_commit.call_count >= 2
        raise ValueError("Last.fm API error")

    with (
        patch.object(
            db_session,
            "commit",
            wraps=db_session.commit,
        ) as mock_commit,
        patch(
            "app.services.listening_history.authenticated_api_request",
            new_callable=AsyncMock,
            return_value=lastfm_response,
        ),
        patch(
            "app.services.listening_history.resolve_track_metadata",
            return_value=(
                db_session.get(Artist, artist["id"]),
                db_session.get(Album, album["id"]),
                db_session.get(Track, track["id"]),
            ),
        ),
        patch(
            "app.services.listening_history.get_metadata_sync_status",
            return_value={
                "artist": True,
                "album": False,
                "track": False,
            },
        ),
        patch(
            "app.services.metadata_sync.fetch_artist_metadata",
            new_callable=AsyncMock,
            side_effect=fail_metadata_fetch,
        ),
    ):
        result = await sync_listening_history(db_session, user["id"])

    history = (
        db_session.query(ListeningHistory)
        .filter(ListeningHistory.user_id == user["id"])
        .all()
    )

    assert result == 1
    assert len(history) == 1
    assert history[0].track_id == track["id"]
