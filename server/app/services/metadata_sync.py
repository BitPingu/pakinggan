from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy.orm import Session

from app.models.album import Album
from app.models.artist import Artist
from app.models.track import Track
from app.services.lastfm_metadata import (
    get_album_info,
    get_album_top_tags,
    get_artist_info,
    get_artist_top_tags,
    get_track_info,
    get_track_top_tags,
    parse_album_metadata,
    parse_artist_metadata,
    parse_track_metadata,
)
from app.services.music_metadata import update_entity_genres

# Defines how frequently music metadata should be refreshed.
ARTIST_METADATA_REFRESH_INTERVAL = timedelta(days=90)
ALBUM_METADATA_REFRESH_INTERVAL = timedelta(days=180)
TRACK_METADATA_REFRESH_INTERVAL = timedelta(days=90)


# Checks whether an entity's metadata needs synchronization.
def needs_metadata_sync(
    entity,
    refresh_interval: timedelta,
) -> bool:
    if entity.metadata_updated_at is None:
        return True

    updated_at = entity.metadata_updated_at

    # Treats timestamps without timezone information as UTC.
    if updated_at.tzinfo is None:
        updated_at = updated_at.replace(tzinfo=timezone.utc)

    return datetime.now(timezone.utc) - updated_at >= refresh_interval


# Determines which related entities need metadata synchronization.
def get_metadata_sync_status(
    artist: Artist | None,
    album: Album | None,
    track: Track | None,
) -> dict[str, bool]:
    return {
        "artist": bool(
            artist
            and needs_metadata_sync(
                artist,
                ARTIST_METADATA_REFRESH_INTERVAL,
            )
        ),
        "album": bool(
            album
            and needs_metadata_sync(
                album,
                ALBUM_METADATA_REFRESH_INTERVAL,
            )
        ),
        "track": bool(
            track
            and needs_metadata_sync(
                track,
                TRACK_METADATA_REFRESH_INTERVAL,
            )
        ),
    }


# Fetches metadata for related entities that need synchronization.
async def fetch_stale_metadata(
    artist_name: str,
    album_name: str | None,
    track_name: str,
    status: dict[str, bool],
    client: httpx.AsyncClient | None = None,
) -> dict:
    metadata = {}

    if status["artist"]:
        try:
            metadata["artist"] = await fetch_artist_metadata(artist_name, client)
        except (httpx.HTTPError, ValueError):
            pass

    if status["album"] and album_name:
        try:
            metadata["album"] = await fetch_album_metadata(
                album_name,
                artist_name,
                client,
            )
        except (httpx.HTTPError, ValueError):
            pass

    if status["track"]:
        try:
            metadata["track"] = await fetch_track_metadata(
                track_name,
                artist_name,
                client,
            )
        except (httpx.HTTPError, ValueError):
            pass

    return metadata


# Retrieves and parses artist metadata from Last.fm.
async def fetch_artist_metadata(
    artist_name: str,
    client: httpx.AsyncClient | None = None,
) -> dict:
    info = await get_artist_info(artist_name, client)
    top_tags = await get_artist_top_tags(artist_name, client)

    return parse_artist_metadata(info, top_tags)


# Applies fetched artist metadata to the database entity.
def apply_artist_metadata(
    artist: Artist,
    metadata: dict,
    db: Session,
) -> Artist:
    if metadata["biography"]:
        artist.biography = metadata["biography"]

    if metadata["image_url"]:
        artist.image_url = metadata["image_url"]

    if metadata["genres"]:
        update_entity_genres(artist, metadata["genres"], db)

    artist.metadata_updated_at = datetime.now(timezone.utc)

    db.flush()

    return artist


# Synchronizes an artist's metadata using Last.fm.
async def sync_artist_metadata(
    artist: Artist,
    db: Session,
    client: httpx.AsyncClient | None = None,
) -> Artist:
    metadata = await fetch_artist_metadata(artist.name, client)
    return apply_artist_metadata(artist, metadata, db)


# Retrieves and parses album metadata from Last.fm.
async def fetch_album_metadata(
    album_name: str,
    artist_name: str,
    client: httpx.AsyncClient | None = None,
) -> dict:
    info = await get_album_info(album_name, artist_name, client)
    top_tags = await get_album_top_tags(album_name, artist_name, client)

    return parse_album_metadata(info, top_tags)


# Applies fetched album metadata to the database entity.
def apply_album_metadata(
    album: Album,
    metadata: dict,
    db: Session,
) -> Album:
    if metadata["release_date"]:
        album.release_date = metadata["release_date"]

    if metadata["image_url"]:
        album.image_url = metadata["image_url"]

    if metadata["genres"]:
        update_entity_genres(album, metadata["genres"], db)

    album.metadata_updated_at = datetime.now(timezone.utc)

    db.flush()

    return album


# Synchronizes an album's metadata using Last.fm.
async def sync_album_metadata(
    album: Album,
    db: Session,
    client: httpx.AsyncClient | None = None,
) -> Album:
    metadata = await fetch_album_metadata(
        album.title,
        album.artist.name,
        client,
    )
    return apply_album_metadata(album, metadata, db)


# Retrieves and parses track metadata from Last.fm.
async def fetch_track_metadata(
    track_name: str,
    artist_name: str,
    client: httpx.AsyncClient | None = None,
) -> dict:
    info = await get_track_info(track_name, artist_name, client)
    top_tags = await get_track_top_tags(track_name, artist_name, client)

    return parse_track_metadata(info, top_tags)


# Applies fetched track metadata to the database entity.
def apply_track_metadata(
    track: Track,
    metadata: dict,
    db: Session,
) -> Track:
    if metadata["description"]:
        track.description = metadata["description"]

    if metadata["duration"] is not None:
        track.duration = metadata["duration"]

    if metadata["genres"]:
        update_entity_genres(track, metadata["genres"], db)

    track.metadata_updated_at = datetime.now(timezone.utc)

    db.flush()

    return track


# Applies fetched metadata to related entities.
def apply_stale_metadata(
    artist: Artist | None,
    album: Album | None,
    track: Track | None,
    metadata: dict,
    db: Session,
) -> None:
    if artist and "artist" in metadata:
        apply_artist_metadata(artist, metadata["artist"], db)

    if album and "album" in metadata:
        apply_album_metadata(album, metadata["album"], db)

    if track and "track" in metadata:
        apply_track_metadata(track, metadata["track"], db)


# Synchronizes a track's metadata using Last.fm.
async def sync_track_metadata(
    track: Track,
    db: Session,
    client: httpx.AsyncClient | None = None,
) -> Track:
    metadata = await fetch_track_metadata(
        track.title,
        track.artist.name,
        client,
    )
    return apply_track_metadata(track, metadata, db)


# Synchronizes missing or stale metadata for a track and its related entities.
async def sync_track_metadata_if_needed(
    artist: Artist | None,
    album: Album | None,
    track: Track | None,
    db: Session,
) -> None:
    if artist and needs_metadata_sync(artist, ARTIST_METADATA_REFRESH_INTERVAL):
        try:
            await sync_artist_metadata(artist, db)
        except (httpx.HTTPError, ValueError):
            pass

    if album and needs_metadata_sync(album, ALBUM_METADATA_REFRESH_INTERVAL):
        try:
            await sync_album_metadata(album, db)
        except (httpx.HTTPError, ValueError):
            pass

    if artist and track and needs_metadata_sync(track, TRACK_METADATA_REFRESH_INTERVAL):
        try:
            await sync_track_metadata(track, db)
        except (httpx.HTTPError, ValueError):
            pass
