import { useLibrary } from '../hooks/useLibrary'
import PageHeader from '../components/PageHeader/PageHeader'
import EmptyState from '../components/EmptyState/EmptyState'
import LibrarySectionHeader from '../components/LibrarySectionHeader/LibrarySectionHeader'
import { Music2 } from 'lucide-react'

// Displays the tracks available in the shared music catalogue.
function TracksPage() {
  const { tracks, albums, artists, isLoading, error } = useLibrary()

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
