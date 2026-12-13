import { useState } from 'react'
import { Check, Music2, Plus, X } from 'lucide-react'
import { useLibrary } from '../hooks/useLibrary'
import { useCollection } from '../hooks/useCollection'
import type { Track } from '../types/music'
import PageHeader from '../components/PageHeader/PageHeader'
import EmptyState from '../components/EmptyState/EmptyState'
import LibrarySectionHeader from '../components/LibrarySectionHeader/LibrarySectionHeader'
import '../styles/collection.css'

// Displays the tracks available in the shared music catalogue.
function TracksPage() {
  const { tracks, albums, artists, isLoading, error } = useLibrary()
  const {
    collection,
    isLoading: isCollectionLoading,
    addTrack,
    removeTrack,
  } = useCollection()

  // Tracks the track currently being saved or removed.
  const [processingTrackId, setProcessingTrackId] = useState<number | null>(
    null,
  )

  // Stores errors returned by collection actions.
  const [actionError, setActionError] = useState<string | null>(null)

  // Checks whether a track is already in the personal collection.
  function isSaved(trackId: number) {
    return collection.tracks.some((track) => track.id === trackId)
  }

  // Adds or removes a track from the personal collection.
  async function handleCollectionToggle(track: Track) {
    setProcessingTrackId(track.id)
    setActionError(null)

    try {
      if (isSaved(track.id)) {
        await removeTrack(track.id)
      } else {
        await addTrack(track)
      }
    } catch (error) {
      setActionError(
        error instanceof Error
          ? error.message
          : 'Unable to update your collection.',
      )
    } finally {
      setProcessingTrackId(null)
    }
  }

  // Formats a track duration as minutes and seconds.
  function formatDuration(duration: number | null) {
    if (duration === null) return 'Unknown duration'

    const minutes = Math.floor(duration / 60)
    const seconds = String(duration % 60).padStart(2, '0')

    return `${minutes}:${seconds}`
  }

  return (
    <>
      {/* Page heading */}
      <PageHeader
        eyebrow="EXPLORE"
        title="Tracks"
        description="Discover tracks in the pakinggan music catalogue."
      />

      <section className="library-section">
        <LibrarySectionHeader
          title="All Tracks"
          count={
            isLoading
              ? '…'
              : error
                ? '—'
                : `${tracks.length} ${tracks.length === 1 ? 'track' : 'tracks'}`
          }
        />

        {/* Displays collection action errors */}
        {actionError && (
          <p className="form-error" role="alert">
            {actionError}
          </p>
        )}

        {/* Loading, error, empty, and populated states */}
        {isLoading ? (
          <EmptyState message="Loading tracks…" loading />
        ) : error ? (
          <EmptyState message={error} />
        ) : tracks.length === 0 ? (
          <EmptyState
            icon={Music2}
            title="No tracks available"
            description="Tracks will appear here as the shared music catalogue grows."
          />
        ) : (
          // Display the track cards
          <div className="library-list">
            {tracks.map((track) => {
              const album = albums.find(
                (currentAlbum) => currentAlbum.id === track.album_id,
              )

              const artist = artists.find(
                (currentArtist) => currentArtist.id === album?.artist_id,
              )

              const saved = isSaved(track.id)
              const isProcessing = processingTrackId === track.id

              return (
                <div className="stat-card" key={track.id}>
                  {/* Display the track title and metadata */}
                  <h3>{track.title}</h3>
                  <span className="album-card-artist">
                    {album?.title ?? 'Unknown album'}
                    {artist ? ` · ${artist.name}` : ''}
                    {' · '}
                    {formatDuration(track.duration)}
                  </span>

                  {/* Save or remove the track from the personal collection */}
                  <div className="library-card-actions">
                    <button
                      className={
                        saved
                          ? 'collection-remove-button'
                          : 'collection-save-button'
                      }
                      onClick={() => handleCollectionToggle(track)}
                      disabled={isCollectionLoading || isProcessing}
                      aria-label={
                        saved
                          ? `Remove ${track.title} from collection`
                          : `Save ${track.title} to collection`
                      }
                    >
                      {saved ? <X size={16} /> : <Plus size={16} />}
                      {isProcessing ? 'Updating…' : saved ? 'Remove' : 'Save'}
                    </button>

                    {saved && (
                      <span className="collection-saved-indicator">
                        <Check size={14} />
                        Saved
                      </span>
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </section>
    </>
  )
}

export default TracksPage
