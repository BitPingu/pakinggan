from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database import get_db
from app.models.album import Album
from app.models.artist import Artist
from app.models.collection_associations import (
    user_albums,
    user_artists,
    user_tracks,
)
from app.models.track import Track
from app.models.user import User
from app.schemas.collection import CollectionResponse

# Defines the API endpoints for managing a user's personal music collection.
router = APIRouter(
    prefix="/api/collection",
    tags=["Collection"],
)


# Retrieves the authenticated user's saved artists, albums, and tracks.
@router.get("/", response_model=CollectionResponse)
def get_collection(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    artists = (
        db.query(Artist)
        .join(user_artists, user_artists.c.artist_id == Artist.id)
        .filter(user_artists.c.user_id == current_user.id)
        .order_by(Artist.id.asc())
        .all()
    )

    albums = (
        db.query(Album)
        .join(user_albums, user_albums.c.album_id == Album.id)
        .filter(user_albums.c.user_id == current_user.id)
        .order_by(Album.id.asc())
        .all()
    )

    tracks = (
        db.query(Track)
        .join(user_tracks, user_tracks.c.track_id == Track.id)
        .filter(user_tracks.c.user_id == current_user.id)
        .order_by(Track.id.asc())
        .all()
    )

    return {
        "artists": artists,
        "albums": albums,
        "tracks": tracks,
    }


# Adds an existing artist to the user's collection.
@router.post("/artists/{artist_id}", status_code=status.HTTP_204_NO_CONTENT)
def add_artist_to_collection(
    artist_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    artist = db.get(Artist, artist_id)

    if artist is None:
        raise HTTPException(
            status_code=404,
            detail="Artist not found",
        )

    statement = (
        insert(user_artists)
        .values(user_id=current_user.id, artist_id=artist_id)
        .on_conflict_do_nothing()
    )

    db.execute(statement)
    db.commit()


# Removes an artist from the user's collection.
@router.delete("/artists/{artist_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_artist_from_collection(
    artist_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    artist = db.get(Artist, artist_id)

    if artist is None:
        raise HTTPException(
            status_code=404,
            detail="Artist not found",
        )

    statement = delete(user_artists).where(
        user_artists.c.user_id == current_user.id,
        user_artists.c.artist_id == artist_id,
    )

    db.execute(statement)
    db.commit()


# Adds an existing album to the user's collection.
@router.post("/albums/{album_id}", status_code=status.HTTP_204_NO_CONTENT)
def add_album_to_collection(
    album_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    album = db.get(Album, album_id)

    if album is None:
        raise HTTPException(
            status_code=404,
            detail="Album not found",
        )

    statement = (
        insert(user_albums)
        .values(user_id=current_user.id, album_id=album_id)
        .on_conflict_do_nothing()
    )

    db.execute(statement)
    db.commit()


# Removes an album from the user's collection.
@router.delete("/albums/{album_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_album_from_collection(
    album_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    album = db.get(Album, album_id)

    if album is None:
        raise HTTPException(
            status_code=404,
            detail="Album not found",
        )

    statement = delete(user_albums).where(
        user_albums.c.user_id == current_user.id,
        user_albums.c.album_id == album_id,
    )

    db.execute(statement)
    db.commit()


# Adds an existing track to the user's collection.
@router.post("/tracks/{track_id}", status_code=status.HTTP_204_NO_CONTENT)
def add_track_to_collection(
    track_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    track = db.get(Track, track_id)

    if track is None:
        raise HTTPException(
            status_code=404,
            detail="Track not found",
        )

    statement = (
        insert(user_tracks)
        .values(user_id=current_user.id, track_id=track_id)
        .on_conflict_do_nothing()
    )

    db.execute(statement)
    db.commit()


# Removes a track from the user's collection.
@router.delete("/tracks/{track_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_track_from_collection(
    track_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    track = db.get(Track, track_id)

    if track is None:
        raise HTTPException(
            status_code=404,
            detail="Track not found",
        )

    statement = delete(user_tracks).where(
        user_tracks.c.user_id == current_user.id,
        user_tracks.c.track_id == track_id,
    )

    db.execute(statement)
    db.commit()
