from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.album import Album
from app.models.artist import Artist
from app.models.track import Track
from app.schemas.lastfm import LastFMTrack, NowPlayingMetadata
from app.services.metadata_sync import (
    apply_stale_metadata,
    fetch_stale_metadata,
    get_metadata_sync_status,
)
from app.services.music_metadata import resolve_track_metadata


# Resolves and synchronizes metadata for the currently playing track.
async def sync_now_playing_metadata(
    metadata: LastFMTrack,
    db: Session,
) -> NowPlayingMetadata:
    try:
        artist, album, track = resolve_track_metadata(metadata, db)

        status = get_metadata_sync_status(artist, album, track)

        artist_id = artist.id
        album_id = album.id if album else None
        track_id = track.id

        db.commit()

        fetched_metadata = await fetch_stale_metadata(
            artist_name=metadata.artist,
            album_name=metadata.album,
            track_name=metadata.name,
            status=status,
        )

        artist = db.get(Artist, artist_id)
        album = db.get(Album, album_id) if album_id else None
        track = db.get(Track, track_id)

        apply_stale_metadata(
            artist,
            album,
            track,
            fetched_metadata,
            db,
        )

        result = NowPlayingMetadata(
            artist=artist,
            album=album,
            track=track,
        )

        db.commit()

        return result

    except SQLAlchemyError:
        db.rollback()
        raise
