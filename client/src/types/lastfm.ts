// Represents the user's Last.fm connection status.
export interface LastFMStatus {
  connected: boolean
  lastfm_username: string | null
}

// Represents a recently played Last.fm track.
export interface LastFMTrack {
  name: string
  artist: string
  album: string | null
  url: string | null
  image: string | null
  played_at: string | null
  nowplaying: boolean
}

// Represents the user's recent Last.fm tracks.
export interface LastFMRecentTracks {
  tracks: LastFMTrack[]
}

// Represents the user's currently playing Last.fm track.
export interface LastFMNowPlaying {
  track: LastFMTrack | null
  metadata: NowPlayingMetadata | null
}

// Represents supplementary information about a track.
export interface TrackMetadata {
  genres: string[]
  releaseDate: string | null
  duration: number | null
  description: string | null
  sourceUrl: string | null
}

// Represents supplementary information about an artist.
export interface ArtistMetadata {
  image: string | null
  biography: string | null
  genres: string[]
  sourceUrl: string | null
}

// Represents artist information from the database.
export interface NowPlayingArtist {
  id: number
  name: string
  biography: string | null
  image_url: string | null
  genres: string[]
}

// Represents album information from the database.
export interface NowPlayingAlbum {
  id: number
  title: string
  artist_id: number
  release_date: string | null
  image_url: string | null
  genres: string[]
}

// Represents track information from the database.
export interface NowPlayingTrack {
  id: number
  title: string
  duration: number | null
  artist_id: number
  album_id: number | null
  description: string | null
  genres: string[]
}

// Represents supplementary database metadata for the current track.
export interface NowPlayingMetadata {
  artist: NowPlayingArtist
  album: NowPlayingAlbum | null
  track: NowPlayingTrack
}
