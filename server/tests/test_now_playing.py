from unittest.mock import AsyncMock

import pytest

from app.schemas.lastfm import LastFMTrack
from app.services.now_playing import sync_now_playing_metadata


# Resolves music records and returns their metadata.
@pytest.mark.asyncio
async def test_sync_now_playing_metadata(db_session, monkeypatch):
    monkeypatch.setattr(
        "app.services.now_playing.get_metadata_sync_status",
        lambda artist, album, track: {
            "artist": False,
            "album": False,
            "track": False,
        },
    )

    mock_fetch = AsyncMock(return_value={})

    monkeypatch.setattr(
        "app.services.now_playing.fetch_stale_metadata",
        mock_fetch,
    )

    metadata = LastFMTrack(
        name="Paranoid Android",
        artist="Radiohead",
        album="OK Computer",
    )

    result = await sync_now_playing_metadata(metadata, db_session)

    assert result.artist.name == "Radiohead"
    assert result.album.title == "OK Computer"
    assert result.track.title == "Paranoid Android"

    mock_fetch.assert_awaited_once_with(
        artist_name="Radiohead",
        album_name="OK Computer",
        track_name="Paranoid Android",
        status={
            "artist": False,
            "album": False,
            "track": False,
        },
    )
