from datetime import datetime, timedelta, timezone

import pytest

from app.models.album import Album
from app.models.artist import Artist
from app.services import catalogue_sync


# Creates artists with different metadata timestamps.
def test_get_stale_artist_ids(db_session):
    now = datetime.now(timezone.utc)

    missing = Artist(name="Missing Metadata")
    stale = Artist(
        name="Stale Metadata",
        metadata_updated_at=now - timedelta(days=100),
    )
    fresh = Artist(
        name="Fresh Metadata",
        metadata_updated_at=now - timedelta(days=10),
    )

    db_session.add_all([missing, stale, fresh])
    db_session.flush()

    artist_ids = catalogue_sync.get_stale_entity_ids(
        db_session,
        Artist,
        catalogue_sync.ARTIST_METADATA_REFRESH_INTERVAL,
    )

    assert artist_ids == [missing.id, stale.id]


# Only the oldest stale albums are selected, up to the batch limit.
def test_get_stale_album_ids_respects_batch_size(db_session):
    now = datetime.now(timezone.utc)

    artist = Artist(name="Test Artist")
    db_session.add(artist)
    db_session.flush()

    albums = [
        Album(
            title=f"Album {index}",
            artist_id=artist.id,
            metadata_updated_at=now - timedelta(days=200 + index),
        )
        for index in range(3)
    ]

    db_session.add_all(albums)
    db_session.flush()

    album_ids = catalogue_sync.get_stale_entity_ids(
        db_session,
        Album,
        catalogue_sync.ALBUM_METADATA_REFRESH_INTERVAL,
        batch_size=2,
    )

    expected_ids = [
        album.id
        for album in sorted(
            albums,
            key=lambda album: album.metadata_updated_at,
        )[:2]
    ]

    assert album_ids == expected_ids


# Successfully synchronized artists are committed and counted.
@pytest.mark.asyncio
async def test_sync_artists_success(db_session, monkeypatch):
    artist = Artist(name="Radiohead")
    db_session.add(artist)
    db_session.flush()

    async def mock_sync_artist_metadata(artist, db, client):
        artist.biography = "English rock band."
        artist.metadata_updated_at = datetime.now(timezone.utc)
        return artist

    monkeypatch.setattr(
        catalogue_sync,
        "sync_artist_metadata",
        mock_sync_artist_metadata,
    )

    synced_count = await catalogue_sync.sync_artists(
        db_session,
        None,
        [artist.id],
    )

    assert synced_count == 1
    assert artist.biography == "English rock band."
    assert artist.metadata_updated_at is not None


# A failed artist synchronization does not stop the remaining batch.
@pytest.mark.asyncio
async def test_sync_artists_continues_after_failure(db_session, monkeypatch):
    failed_artist = Artist(name="Failed Artist")
    successful_artist = Artist(name="Successful Artist")

    db_session.add_all([failed_artist, successful_artist])
    db_session.flush()
    db_session.commit()

    async def mock_sync_artist_metadata(artist, db, client):
        if artist.id == failed_artist.id:
            raise ValueError("Metadata unavailable")

        artist.biography = "Successfully synchronized."
        artist.metadata_updated_at = datetime.now(timezone.utc)
        return artist

    monkeypatch.setattr(
        catalogue_sync,
        "sync_artist_metadata",
        mock_sync_artist_metadata,
    )

    synced_count = await catalogue_sync.sync_artists(
        db_session,
        None,
        [failed_artist.id, successful_artist.id],
    )

    assert synced_count == 1

    refreshed_artist = db_session.get(Artist, successful_artist.id)

    assert refreshed_artist.biography == "Successfully synchronized."
    assert refreshed_artist.metadata_updated_at is not None


# Successfully synchronized albums are committed and counted.
@pytest.mark.asyncio
async def test_sync_albums_success(db_session, monkeypatch):
    artist = Artist(name="Radiohead")
    db_session.add(artist)
    db_session.flush()

    album = Album(
        title="OK Computer",
        artist_id=artist.id,
    )
    db_session.add(album)
    db_session.flush()

    async def mock_sync_album_metadata(album, db, client):
        album.image_url = "https://example.com/album.jpg"
        album.metadata_updated_at = datetime.now(timezone.utc)
        return album

    monkeypatch.setattr(
        catalogue_sync,
        "sync_album_metadata",
        mock_sync_album_metadata,
    )

    synced_count = await catalogue_sync.sync_albums(
        db_session,
        None,
        [album.id],
    )

    assert synced_count == 1
    assert album.image_url == "https://example.com/album.jpg"
    assert album.metadata_updated_at is not None


# Invalid batch sizes are rejected.
@pytest.mark.parametrize("batch_size", [0, -1])
@pytest.mark.asyncio
async def test_sync_catalogue_metadata_rejects_invalid_batch_size(batch_size):
    with pytest.raises(ValueError, match="batch_size must be at least 1"):
        await catalogue_sync.sync_catalogue_metadata(batch_size)
