import { createContext } from 'react'
import type { Album, Artist, Track } from '../types/music'

// Defines the personal music collection data and functions shared across the application.
export interface CollectionContextType {
  collection: {
    artists: Artist[]
    albums: Album[]
    tracks: Track[]
  }
  isLoading: boolean
  error: string | null
  addArtist: (artist: Artist) => Promise<void>
  removeArtist: (artistId: number) => Promise<void>
  addAlbum: (album: Album) => Promise<void>
  removeAlbum: (albumId: number) => Promise<void>
  addTrack: (track: Track) => Promise<void>
  removeTrack: (trackId: number) => Promise<void>
  refreshCollection: () => Promise<void>
}

// Creates the personal music collection context.
export const CollectionContext = createContext<
  CollectionContextType | undefined
>(undefined)
