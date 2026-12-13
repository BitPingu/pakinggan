from sqlalchemy import Column, ForeignKey, Table

from app.database import Base

# Associates users with their saved artists.
user_artists = Table(
    "user_artists",
    Base.metadata,
    Column(
        "user_id",
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "artist_id",
        ForeignKey("artists.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


# Associates users with their saved albums.
user_albums = Table(
    "user_albums",
    Base.metadata,
    Column(
        "user_id",
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "album_id",
        ForeignKey("albums.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


# Associates users with their saved tracks.
user_tracks = Table(
    "user_tracks",
    Base.metadata,
    Column(
        "user_id",
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "track_id",
        ForeignKey("tracks.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)
