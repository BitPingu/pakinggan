import { useState } from 'react'
import { Users } from 'lucide-react'
import { useLibrary } from '../hooks/useLibrary'
import { useCollection } from '../hooks/useCollection'
import type { Artist } from '../types/music'
import PageHeader from '../components/PageHeader/PageHeader'
import EmptyState from '../components/EmptyState/EmptyState'
import LibrarySectionHeader from '../components/LibrarySectionHeader/LibrarySectionHeader'
import CollectionButton from '../components/CollectionButton/CollectionButton'
import MusicCard from '../components/MusicCard/MusicCard'
import '../styles/collection.css'

// Displays the artists available in the shared music catalogue.
function ArtistsPage() {
  const { artists, isLoading, error } = useLibrary()
  const {
    collection,
    isLoading: isCollectionLoading,
    addArtist,
    removeArtist,
  } = useCollection()

  // Tracks the artist currently being saved or removed.
  const [processingArtistId, setProcessingArtistId] = useState<number | null>(
    null,
  )

  // Stores errors returned by collection actions.
  const [actionError, setActionError] = useState<string | null>(null)

  // Checks whether an artist is already in the personal collection.
  function isSaved(artistId: number) {
    return collection.artists.some((artist) => artist.id === artistId)
  }

  // Adds or removes an artist from the personal collection.
  async function handleCollectionToggle(artist: Artist) {
    setProcessingArtistId(artist.id)
    setActionError(null)

    try {
      if (isSaved(artist.id)) {
        await removeArtist(artist.id)
      } else {
        await addArtist(artist)
      }
    } catch (error) {
      setActionError(
        error instanceof Error
          ? error.message
          : 'Unable to update your collection.',
      )
    } finally {
      setProcessingArtistId(null)
    }
  }

  return (
    <>
      {/* Page heading */}
      <PageHeader
        eyebrow="EXPLORE"
        title="Artists"
        description="Discover artists in the pakinggan music catalogue."
      />

      <section className="library-section">
        <LibrarySectionHeader
          title="All Artists"
          count={
            isLoading
              ? '…'
              : error
                ? '—'
                : `${artists.length} ${artists.length === 1 ? 'artist' : 'artists'}`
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
          <EmptyState message="Loading artists…" loading />
        ) : error ? (
          <EmptyState message={error} />
        ) : artists.length === 0 ? (
          <EmptyState
            icon={Users}
            title="No artists available"
            description="Artists will appear here as the shared music catalogue grows."
          />
        ) : (
          // Display the artist cards
          <div className="library-list">
            {artists.map((artist: Artist) => {
              const saved = isSaved(artist.id)
              const isProcessing = processingArtistId === artist.id

              return (
                <MusicCard
                  key={artist.id}
                  title={artist.name}
                  subtitle="Artist"
                  imageUrl={artist.image_url}
                  icon={Users}
                  isSaved={saved}
                  action={
                    <CollectionButton
                      isSaved={saved}
                      isLoading={isCollectionLoading || isProcessing}
                      onClick={() => handleCollectionToggle(artist)}
                    />
                  }
                />
              )
            })}
          </div>
        )}
      </section>
    </>
  )
}

export default ArtistsPage
