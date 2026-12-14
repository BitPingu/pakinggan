import { apiRequest } from './request'
import type { Collection } from '../types/collection'

// Fetches the authenticated user's personal music collection.
export async function getCollection(): Promise<Collection> {
  return apiRequest<Collection>('/api/collection/', {
    auth: true,
  })
}

// Saves an artist to the authenticated user's collection.
export async function addArtistToCollection(artistId: number): Promise<void> {
  await apiRequest<void>(`/api/collection/artists/${artistId}`, {
    method: 'POST',
    auth: true,
  })
}

// Removes an artist from the authenticated user's collection.
export async function removeArtistFromCollection(
  artistId: number,
): Promise<void> {
  await apiRequest<void>(`/api/collection/artists/${artistId}`, {
    method: 'DELETE',
    auth: true,
  })
}

// Saves an album to the authenticated user's collection.
export async function addAlbumToCollection(albumId: number): Promise<void> {
  await apiRequest<void>(`/api/collection/albums/${albumId}`, {
    method: 'POST',
    auth: true,
  })
}

// Removes an album from the authenticated user's collection.
export async function removeAlbumFromCollection(
  albumId: number,
): Promise<void> {
  await apiRequest<void>(`/api/collection/albums/${albumId}`, {
    method: 'DELETE',
    auth: true,
  })
}

// Saves a track to the authenticated user's collection.
export async function addTrackToCollection(trackId: number): Promise<void> {
  await apiRequest<void>(`/api/collection/tracks/${trackId}`, {
    method: 'POST',
    auth: true,
  })
}

// Removes a track from the authenticated user's collection.
export async function removeTrackFromCollection(
  trackId: number,
): Promise<void> {
  await apiRequest<void>(`/api/collection/tracks/${trackId}`, {
    method: 'DELETE',
    auth: true,
  })
}
