// Represents a user's personal music collection.
import type { Album, Artist, Track } from './music'

// Represents the artists, albums, and tracks saved by a user.
export interface Collection {
  artists: Artist[]
  albums: Album[]
  tracks: Track[]
}
