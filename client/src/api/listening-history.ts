import { apiRequest } from './request'
import type {
  ListeningHistoryEntry,
  TopArtist,
} from '../types/listening-history'

// Fetches a paginated list of the user's listening history.
export async function getListeningHistory(
  limit: number = 20,
  offset: number = 0,
): Promise<ListeningHistoryEntry[]> {
  return apiRequest<ListeningHistoryEntry[]>(
    `/api/listening-history/?limit=${limit}&offset=${offset}`,
    { auth: true },
  )
}

// Fetches the user's most-played artists.
export async function getTopArtists(limit: number = 5): Promise<TopArtist[]> {
  return apiRequest<TopArtist[]>(
    `/api/listening-history/top-artists?limit=${limit}`,
    { auth: true },
  )
}

// Fetches the user's total listening time in milliseconds.
export async function getListeningTime(): Promise<number> {
  return apiRequest<number>('/api/listening-history/listening-time', {
    auth: true,
  })
}

// Syncs a page of the user's listening history with Last.fm.
export async function syncListeningHistory(
  page: number = 1,
): Promise<{ imported: number }> {
  return apiRequest<{ imported: number }>(
    `/api/listening-history/sync?page=${page}`,
    {
      method: 'POST',
      auth: true,
    },
  )
}
