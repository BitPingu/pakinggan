import { useState } from 'react'
import { Check, Disc3, Plus, X } from 'lucide-react'
import { useLibrary } from '../hooks/useLibrary'
import { useCollection } from '../hooks/useCollection'
import type { Album } from '../types/music'
import PageHeader from '../components/PageHeader/PageHeader'
import EmptyState from '../components/EmptyState/EmptyState'
import LibrarySectionHeader from '../components/LibrarySectionHeader/LibrarySectionHeader'
import '../styles/collection.css'

// Displays the albums available in the shared music catalogue.
function AlbumsPage() {
  const { albums, artists, isLoading, error } = useLibrary()
  const {
    collection,
    isLoading: isCollectionLoading,
    addAlbum,
    removeAlbum,
  } = useCollection()

  // Tracks the album currently being saved or removed.
  const [processingAlbumId, setProcessingAlbumId] = useState<number | null>(
    null,
  )

  // Stores errors returned by collection actions.
  const [actionError, setActionError] = useState<string | null>(null)

  // Checks whether an album is already in the personal collection.
  function isSaved(albumId: number) {
    return collection.albums.some((album) => album.id === albumId)
  }

  // Adds or removes an album from the personal collection.
  async function handleCollectionToggle(album: Album) {
    setProcessingAlbumId(album.id)
    setActionError(null)

    try {
      if (isSaved(album.id)) {
        await removeAlbum(album.id)
      } else {
        await addAlbum(album)
      }
    } catch (error) {
      setActionError(
        error instanceof Error
          ? error.message
          : 'Unable to update your collection.',
      )
    } finally {
      setProcessingAlbumId(null)
    }
  }

  return (
    <>
      {/* Page heading */}
      <PageHeader
        eyebrow="EXPLORE"
        title="Albums"
        description="Discover albums in the pakingan music catalogue."
      />

      <section className="library-section">
        <LibrarySectionHeader
          title="All Albums"
          count={
            isLoading
              ? '…'
              : error
                ? '—'
                : `${albums.length} ${albums.length === 1 ? 'album' : 'albums'}`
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
          <EmptyState message="Loading albums…" loading />
        ) : error ? (
          <EmptyState message={error} />
        ) : albums.length === 0 ? (
          <EmptyState
            icon={Disc3}
            title="No albums available"
            description="Albums will appear here as the shared music catalogue grows."
          />
        ) : (
          // Display the album cards.
          <div className="library-list">
            {albums.map((album) => {
              // Find the artist associated with the current album.
              const artist = artists.find(
                (currentArtist) => currentArtist.id === album.artist_id,
              )

              const saved = isSaved(album.id)
              const isProcessing = processingAlbumId === album.id

              return (
                <div className="stat-card" key={album.id}>
                  {/* Display the album title and artist */}
                  <h3>{album.title}</h3>
                  <span className="album-card-artist">
                    {artist?.name ?? 'Unknown artist'}
                  </span>

                  {/* Save or remove the album from the personal collection */}
                  <div className="library-card-actions">
                    <button
                      className={
                        saved
                          ? 'collection-remove-button'
                          : 'collection-save-button'
                      }
                      onClick={() => handleCollectionToggle(album)}
                      disabled={isCollectionLoading || isProcessing}
                      aria-label={
                        saved
                          ? `Remove ${album.title} from collection`
                          : `Save ${album.title} to collection`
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

export default AlbumsPage
