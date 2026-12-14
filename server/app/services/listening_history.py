from datetime import datetime, timezone

from sqlalchemy.orm import Session, joinedload

from app.core.lastfm import authenticated_api_request
from app.models.album import Album
from app.models.artist import Artist
from app.models.listening_history import ListeningHistory
from app.models.track import Track
from app.schemas.lastfm import LastFMTrack
from app.services.lastfm import get_user_lastfm_connection
from app.services.metadata_sync import (
    apply_stale_metadata,
    fetch_stale_metadata,
    get_metadata_sync_status,
)
from app.services.music_metadata import resolve_track_metadata


# Converts a Last.fm Unix timestamp into a timezone-aware datetime.
def parse_lastfm_timestamp(timestamp: str) -> datetime:
    return datetime.fromtimestamp(int(timestamp), tz=timezone.utc)


# Retrieves a user's most recently played tracks from listening history.
def get_recent_listening_history(
    db: Session,
    user_id: int,
    limit: int = 5,
) -> list[ListeningHistory]:
    # Retrieves listening-history records with their associated music metadata.
    return (
        db.query(ListeningHistory)
        .options(
            joinedload(ListeningHistory.track).joinedload(Track.artist),
            joinedload(ListeningHistory.track).joinedload(Track.album),
        )
        .filter(ListeningHistory.user_id == user_id)
        .order_by(
            ListeningHistory.played_at.desc(),
            ListeningHistory.id.desc(),
        )
        .limit(limit)
        .all()
    )


# Imports recent listening history from Last.fm.
async def sync_listening_history(
    db: Session,
    user_id: int,
    page: int = 1,
) -> int:
    # Retrieves the user's Last.fm connection and session key.
    connection_data = get_user_lastfm_connection(user_id, db)

    if not connection_data:
        return 0

    _, session_key = connection_data

    # Ends the database transaction before making the external API request.
    db.commit()

    # Fetches the user's 20 most recently played tracks.
    response = await authenticated_api_request(
        session_key=session_key,
        method="user.getRecentTracks",
        params={
            "limit": "20",
            "page": str(page),
        },
    )

    # Returns zero if the Last.fm request fails or no connection exists.
    if not response:
        return 0

    # Extracts the recently played tracks from the API response.
    recent_tracks_data = response.get("recenttracks")

    if not isinstance(recent_tracks_data, dict):
        return 0

    recent_tracks = recent_tracks_data.get("track", [])

    # Normalizes a single track response into a list.
    if isinstance(recent_tracks, dict):
        recent_tracks = [recent_tracks]

    # Returns zero if the track collection is invalid.
    if not isinstance(recent_tracks, list):
        return 0

    imported_count = 0

    for raw_track in recent_tracks:
        # Skips entries that are not valid track objects.
        if not isinstance(raw_track, dict):
            continue

        # Skips tracks that are currently playing.
        attributes = raw_track.get("@attr", {}) or {}

        if isinstance(attributes, dict) and attributes.get("nowplaying") == "true":
            continue

        # Extracts the track and artist names.
        track_name = raw_track.get("name")
        artist = raw_track.get("artist")
        artist_name = artist.get("#text") if isinstance(artist, dict) else None

        # Skips tracks with missing or empty names.
        if not isinstance(track_name, str) or not track_name.strip():
            continue

        if not isinstance(artist_name, str) or not artist_name.strip():
            continue

        # Extracts the Unix timestamp from the track's date information.
        date = raw_track.get("date")

        if not isinstance(date, dict):
            continue

        timestamp = date.get("uts")

        # Skips tracks with missing or invalid listening timestamps.
        if not isinstance(timestamp, str) or not timestamp.isdigit():
            continue

        # Extracts the album name when available.
        album = raw_track.get("album")
        album_name = album.get("#text") if isinstance(album, dict) else None

        if not isinstance(album_name, str) or not album_name.strip():
            album_name = None

        # Converts the raw Last.fm response into a validated track schema.
        metadata = LastFMTrack(
            name=track_name,
            artist=artist_name,
            album=album_name or None,
            url=raw_track.get("url"),
            played_at=date.get("#text"),
            uts=timestamp,
        )

        # Resolves the track metadata to existing or newly created records.
        artist, album, track = resolve_track_metadata(metadata, db)

        # Converts the Last.fm timestamp into a timezone-aware datetime.
        played_at = parse_lastfm_timestamp(metadata.uts)

        # Skips plays that have already been imported.
        existing_history = (
            db.query(ListeningHistory)
            .filter(
                ListeningHistory.user_id == user_id,
                ListeningHistory.track_id == track.id,
                ListeningHistory.played_at == played_at,
            )
            .first()
        )

        if existing_history:
            continue

        # Determines which related entities need metadata synchronization.
        metadata_status = get_metadata_sync_status(artist, album, track)

        # Saves the entity IDs before ending the database transaction.
        artist_id = artist.id if artist is not None else None
        album_id = album.id if album is not None else None
        track_id = track.id

        # Ends the database transaction before fetching metadata.
        db.commit()

        # Fetches stale metadata from Last.fm.
        stale_metadata = await fetch_stale_metadata(
            artist_name=metadata.artist,
            album_name=metadata.album,
            track_name=metadata.name,
            status=metadata_status,
        )

        # Reloads the related entities in a new database transaction.
        artist = db.get(Artist, artist_id) if artist_id is not None else None
        album = db.get(Album, album_id) if album_id is not None else None
        track = db.get(Track, track_id)

        # Applies the fetched metadata to the related database records.
        apply_stale_metadata(
            artist=artist,
            album=album,
            track=track,
            metadata=stale_metadata,
            db=db,
        )

        # Creates a listening-history entry for the played track.
        history = ListeningHistory(
            user_id=user_id,
            track_id=track.id,
            played_at=played_at,
        )

        db.add(history)
        imported_count += 1

    # Flushes the imported listening-history entries to the database.
    db.flush()

    return imported_count
