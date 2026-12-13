import { useLibrary } from '../hooks/useLibrary'
import PageHeader from '../components/PageHeader/PageHeader'
import EmptyState from '../components/EmptyState/EmptyState'
import LibrarySectionHeader from '../components/LibrarySectionHeader/LibrarySectionHeader'
import { Disc3 } from 'lucide-react'

// Displays the albums available in the shared music catalogue.
function AlbumsPage() {
  const { albums, artists, isLoading, error } = useLibrary()

  return (
    <>
      {/* Page heading */}
      <PageHeader
        eyebrow="EXPLORE"
        title="Albums"
        description="Discover albums in the pakinggan music catalogue."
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

              return (
                <div className="stat-card" key={album.id}>
                  {/* Display the album title and artist */}
                  <h3>{album.title}</h3>
                  <span className="album-card-artist">
                    {artist?.name ?? 'Unknown artist'}
                  </span>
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
