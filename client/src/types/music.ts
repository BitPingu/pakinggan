// Represents an artist returned by the backend.
export interface Artist {
  id: number
  name: string
  image_url: string | null
}

// Represents an album returned by the backend.
export interface Album {
  id: number
  title: string
  artist_id: number
  image_url: string | null
}

// Represents a track returned by the backend.
export interface Track {
  id: number
  title: string
  duration: number | null
  artist_id: number
  album_id: number | null
}
