import asyncio
import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.album import Album
from app.models.artist import Artist
from app.services.metadata_sync import (
    ALBUM_METADATA_REFRESH_INTERVAL,
    ARTIST_METADATA_REFRESH_INTERVAL,
    sync_album_metadata,
    sync_artist_metadata,
)

logger = logging.getLogger(__name__)

BATCH_SIZE = 10


# Retrieves IDs of entities with missing or stale metadata.
def get_stale_entity_ids(
    db: Session,
    model,
    refresh_interval,
    batch_size: int = BATCH_SIZE,
) -> list[int]:
    cutoff = datetime.now(timezone.utc) - refresh_interval

    results = (
        db.query(model.id)
        .filter(
            or_(
                model.metadata_updated_at.is_(None),
                model.metadata_updated_at <= cutoff,
            )
        )
        .order_by(
            model.metadata_updated_at.asc().nullsfirst(),
            model.id.asc(),
        )
        .limit(batch_size)
        .all()
    )

    return [entity_id for (entity_id,) in results]


# Synchronizes a batch of artists.
async def sync_artists(
    db: Session,
    client: httpx.AsyncClient,
    artist_ids: list[int],
) -> int:
    synced_count = 0

    for artist_id in artist_ids:
        artist = db.get(Artist, artist_id)

        if artist is None:
            continue

        try:
            await sync_artist_metadata(artist, db, client)
            db.commit()
            synced_count += 1
        except Exception:
            db.rollback()
            logger.exception(
                "Failed to synchronize artist metadata (ID: %s)",
                artist_id,
            )

    return synced_count


# Synchronizes a batch of albums.
async def sync_albums(
    db: Session,
    client: httpx.AsyncClient,
    album_ids: list[int],
) -> int:
    synced_count = 0

    for album_id in album_ids:
        album = db.get(Album, album_id)

        if album is None:
            continue

        try:
            await sync_album_metadata(album, db, client)
            db.commit()
            synced_count += 1
        except Exception:
            db.rollback()
            logger.exception(
                "Failed to synchronize album metadata (ID: %s)",
                album_id,
            )

    return synced_count


# Runs the catalogue metadata synchronization process.
async def sync_catalogue_metadata(
    batch_size: int = BATCH_SIZE,
) -> dict[str, int]:
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")

    db = SessionLocal()

    try:
        artist_ids = get_stale_entity_ids(
            db,
            Artist,
            ARTIST_METADATA_REFRESH_INTERVAL,
            batch_size,
        )

        album_ids = get_stale_entity_ids(
            db,
            Album,
            ALBUM_METADATA_REFRESH_INTERVAL,
            batch_size,
        )

        db.commit()

        async with httpx.AsyncClient() as client:
            artists_synced = await sync_artists(
                db,
                client,
                artist_ids,
            )

            albums_synced = await sync_albums(
                db,
                client,
                album_ids,
            )

        return {
            "artists_synced": artists_synced,
            "albums_synced": albums_synced,
        }
    finally:
        db.close()


# Provides an entry point for running the synchronization process.
if __name__ == "__main__":
    results = asyncio.run(sync_catalogue_metadata())
    print(f"Catalogue metadata synchronization completed: {results}")
