from pydantic import BaseModel, ConfigDict

from app.schemas.album import AlbumResponse
from app.schemas.artist import ArtistResponse
from app.schemas.track import TrackResponse


# Defines the music items saved in a user's personal collection.
class CollectionResponse(BaseModel):
    artists: list[ArtistResponse]
    albums: list[AlbumResponse]
    tracks: list[TrackResponse]

    # Allows the schema to read data from SQLAlchemy model attributes.
    model_config = ConfigDict(from_attributes=True)
