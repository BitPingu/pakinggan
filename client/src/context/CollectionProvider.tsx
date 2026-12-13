import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import {
  addAlbumToCollection,
  addArtistToCollection,
  addTrackToCollection,
  getCollection,
  removeAlbumFromCollection,
  removeArtistFromCollection,
  removeTrackFromCollection,
} from '../api/collection'
import type { Collection } from '../types/collection'
import type { Album, Artist, Track } from '../types/music'
import { useAuth } from '../hooks/useAuth'
import { CollectionContext } from './collection-context'

// Provides personal music collection data and functions to the application.
export function CollectionProvider({ children }: { children: ReactNode }) {
  // Retrieves the authenticated user's session information.
  const { user, isLoading: isAuthLoading } = useAuth()

  // Stores the authenticated user's personal music collection.
  const [collection, setCollection] = useState<Collection>({
    artists: [],
    albums: [],
    tracks: [],
  })

  // Tracks the user associated with the loaded collection.
  const [collectionUserId, setCollectionUserId] = useState<number | null>(null)

  // Tracks whether the initial collection request is in progress.
  const [isLoading, setIsLoading] = useState(false)

  // Stores errors returned by collection requests.
  const [error, setError] = useState<string | null>(null)

  // Tracks the user associated with the current collection request.
  const userIdRef = useRef<number | null>(user?.id ?? null)

  // Invalidates requests started by a previous authentication session.
  const requestGeneration = useRef(0)

  // Fetches the authenticated user's personal music collection.
  const refreshCollection = useCallback(async () => {
    if (!user || isAuthLoading) return

    const userId = user.id
    const generation = requestGeneration.current

    setIsLoading(true)
    setError(null)

    try {
      const result = await getCollection()

      // Ignores results from an outdated authentication session.
      if (
        generation !== requestGeneration.current ||
        userIdRef.current !== userId
      ) {
        return
      }

      setCollection(result)
      setCollectionUserId(userId)
    } catch (error) {
      // Ignores errors from an outdated authentication session.
      if (
        generation !== requestGeneration.current ||
        userIdRef.current !== userId
      ) {
        return
      }

      const message =
        error instanceof Error
          ? error.message
          : 'Failed to load your collection.'

      setError(message)
      throw error
    } finally {
      if (
        generation === requestGeneration.current &&
        userIdRef.current === userId
      ) {
        setIsLoading(false)
      }
    }
  }, [user, isAuthLoading])

  // Loads the collection when authentication restoration is complete.
  useEffect(() => {
    // Keeps the current user ID available to asynchronous operations.
    userIdRef.current = user?.id ?? null

    if (isAuthLoading) return

    // Invalidates requests from the previous authentication session.
    requestGeneration.current += 1

    if (!user) return

    const userId = user.id
    let active = true

    // Fetches the collection for the authenticated user.
    async function loadCollection() {
      setIsLoading(true)
      setError(null)

      try {
        const result = await getCollection()

        if (active && userIdRef.current === userId) {
          setCollection(result)
          setCollectionUserId(userId)
        }
      } catch (error) {
        if (!active || userIdRef.current !== userId) return

        setError(
          error instanceof Error
            ? error.message
            : 'Failed to load your collection.',
        )
      } finally {
        if (active && userIdRef.current === userId) {
          setIsLoading(false)
        }
      }
    }

    loadCollection()

    return () => {
      active = false
    }
  }, [user, isAuthLoading])

  // Saves an artist and updates the local collection.
  async function addArtist(artist: Artist) {
    const userId = user?.id

    if (userId === undefined) return

    await addArtistToCollection(artist.id)

    if (userIdRef.current === userId && collectionUserId === userId) {
      setCollection((current) => ({
        ...current,
        artists: current.artists.some((item) => item.id === artist.id)
          ? current.artists
          : [...current.artists, artist],
      }))
    }
  }

  // Removes an artist and updates the local collection.
  async function removeArtist(artistId: number) {
    const userId = user?.id

    if (userId === undefined) return

    await removeArtistFromCollection(artistId)

    if (userIdRef.current === userId && collectionUserId === userId) {
      setCollection((current) => ({
        ...current,
        artists: current.artists.filter((artist) => artist.id !== artistId),
      }))
    }
  }

  // Saves an album and updates the local collection.
  async function addAlbum(album: Album) {
    const userId = user?.id

    if (userId === undefined) return

    await addAlbumToCollection(album.id)

    if (userIdRef.current === userId && collectionUserId === userId) {
      setCollection((current) => ({
        ...current,
        albums: current.albums.some((item) => item.id === album.id)
          ? current.albums
          : [...current.albums, album],
      }))
    }
  }

  // Removes an album and updates the local collection.
  async function removeAlbum(albumId: number) {
    const userId = user?.id

    if (userId === undefined) return

    await removeAlbumFromCollection(albumId)

    if (userIdRef.current === userId && collectionUserId === userId) {
      setCollection((current) => ({
        ...current,
        albums: current.albums.filter((album) => album.id !== albumId),
      }))
    }
  }

  // Saves a track and updates the local collection.
  async function addTrack(track: Track) {
    const userId = user?.id

    if (userId === undefined) return

    await addTrackToCollection(track.id)

    if (userIdRef.current === userId && collectionUserId === userId) {
      setCollection((current) => ({
        ...current,
        tracks: current.tracks.some((item) => item.id === track.id)
          ? current.tracks
          : [...current.tracks, track],
      }))
    }
  }

  // Removes a track and updates the local collection.
  async function removeTrack(trackId: number) {
    const userId = user?.id

    if (userId === undefined) return

    await removeTrackFromCollection(trackId)

    if (userIdRef.current === userId && collectionUserId === userId) {
      setCollection((current) => ({
        ...current,
        tracks: current.tracks.filter((track) => track.id !== trackId),
      }))
    }
  }

  // Exposes only collection data belonging to the authenticated user.
  const currentCollection =
    user && collectionUserId === user.id
      ? collection
      : { artists: [], albums: [], tracks: [] }

  return (
    <CollectionContext.Provider
      value={{
        collection: currentCollection,
        isLoading,
        error,
        addArtist,
        removeArtist,
        addAlbum,
        removeAlbum,
        addTrack,
        removeTrack,
        refreshCollection,
      }}
    >
      {children}
    </CollectionContext.Provider>
  )
}
