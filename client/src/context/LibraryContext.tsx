import { useEffect, useState, type ReactNode } from 'react'
import { getArtists } from '../api/artists'
import { getAlbums } from '../api/albums'
import { getTracks } from '../api/tracks'
import type { Artist, Album, Track } from '../types/music'
import { LibraryContext } from './library-context'

interface LibraryProviderProps {
  children: ReactNode
}

// Provides shared music catalogue data to authenticated application pages.
function LibraryProvider({ children }: LibraryProviderProps) {
  // Stores the artists, albums, and tracks returned by the backend.
  const [artists, setArtists] = useState<Artist[]>([])
  const [albums, setAlbums] = useState<Album[]>([])
  const [tracks, setTracks] = useState<Track[]>([])

  // Tracks whether the initial library data is loading.
  const [isLoading, setIsLoading] = useState(true)

  // Stores any error that occurs while fetching library data.
  const [error, setError] = useState<string | null>(null)

  // Fetches all library data when the provider first loads.
  useEffect(() => {
    async function fetchLibrary() {
      try {
        // Retrieve all three collections from the backend.
        const [artistData, albumData, trackData] = await Promise.all([
          getArtists(),
          getAlbums(),
          getTracks(),
        ])

        // Save the returned collections in shared state.
        setArtists(artistData)
        setAlbums(albumData)
        setTracks(trackData)
      } catch {
        setError('Unable to load the music catalogue. Please try again later.')
      } finally {
        // Stop displaying the loading state.
        setIsLoading(false)
      }
    }

    fetchLibrary()
  }, [])

  return (
    <LibraryContext.Provider
      value={{
        artists,
        albums,
        tracks,
        isLoading,
        error,
      }}
    >
      {children}
    </LibraryContext.Provider>
  )
}

export default LibraryProvider
