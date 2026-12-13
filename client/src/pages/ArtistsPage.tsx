import { useLibrary } from '../hooks/useLibrary'
import type { Artist } from '../types/music'
import PageHeader from '../components/PageHeader/PageHeader'
import EmptyState from '../components/EmptyState/EmptyState'
import LibrarySectionHeader from '../components/LibrarySectionHeader/LibrarySectionHeader'
import { Users } from 'lucide-react'

// Displays the artists available in the shared music catalogue.
function ArtistsPage() {
  const { artists, isLoading, error } = useLibrary()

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
            {artists.map((artist: Artist) => (
              <div className="stat-card" key={artist.id}>
                {/* Display the artist's name */}
                <h3 className="artist-card-name">{artist.name}</h3>
              </div>
            ))}
          </div>
        )}
      </section>
    </>
  )
}

export default ArtistsPage
