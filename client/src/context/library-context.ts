import { createContext } from 'react'
import type { Artist, Album, Track } from '../types/music'

// Defines the shared music catalogue data available to application pages.
export interface LibraryContextType {
  artists: Artist[]
  albums: Album[]
  tracks: Track[]
  isLoading: boolean
  error: string | null
}

// Provides shared music catalogue data through React Context.
export const LibraryContext = createContext<LibraryContextType | undefined>(
  undefined,
)
