import { useState } from 'react'
import { Disc3, Music2, Users, X } from 'lucide-react'
import EmptyState from '../components/EmptyState/EmptyState'
import LibrarySectionHeader from '../components/LibrarySectionHeader/LibrarySectionHeader'
import PageHeader from '../components/PageHeader/PageHeader'
import { useCollection } from '../hooks/useCollection'
import { useLibrary } from '../hooks/useLibrary'
import '../styles/collection.css'

// Defines the categories available in a user's personal collection.
type CollectionTab = 'artists' | 'albums' | 'tracks'

// Displays the authenticated user's personal music collection.
function MyCollectionPage() {
  const {
    collection,
    isLoading,
    error,
    removeArtist,
    removeAlbum,
    removeTrack,
  } = useCollection()

  const { artists, albums } = useLibrary()

  // Tracks the currently selected collection category.
  const [activeTab, setActiveTab] = useState<CollectionTab>('artists')

  // Tracks the item currently being removed.
  const [removingItem, setRemovingItem] = useState<string | null>(null)

  // Stores errors returned by collection actions.
  const [actionError, setActionError] = useState<string | null>(null)

  // Handles errors returned when removing a collection item.
  async function handleRemove(
    itemKey: string,
    removeAction: () => Promise<void>,
  ) {
    setRemovingItem(itemKey)
    setActionError(null)

    try {
      await removeAction()
    } catch (error) {
      setActionError(
        error instanceof Error
          ? error.message
          : 'Unable to update your collection.',
      )
    } finally {
      setRemovingItem(null)
    }
  }

  // Formats a track duration as minutes and seconds.
  function formatDuration(duration: number | null) {
    if (duration === null) return 'Unknown duration'

    const minutes = Math.floor(duration / 60)
    const seconds = String(duration % 60).padStart(2, '0')

    return `${minutes}:${seconds}`
  }

  // Gets the number of saved items in each collection category.
  const counts = {
    artists: collection.artists.length,
    albums: collection.albums.length,
    tracks: collection.tracks.length,
  }

  // Gets the current category's title and item count.
  const tabDetails = {
    artists: {
      title: 'Saved Artists',
      count: counts.artists,
      singular: 'artist',
      plural: 'artists',
    },
    albums: {
      title: 'Saved Albums',
      count: counts.albums,
      singular: 'album',
      plural: 'albums',
    },
    tracks: {
      title: 'Saved Tracks',
      count: counts.tracks,
      singular: 'track',
      plural: 'tracks',
    },
  }[activeTab]

  return (
    <>
      {/* Page heading */}
      <PageHeader
        eyebrow="MY LIBRARY"
        title="My Collection"
        description="Your personal collection of saved artists, albums, and tracks."
      />

      {/* Collection category tabs */}
      <section className="collection-section">
        <div
          className="collection-tabs"
          role="tablist"
          aria-label="Collection categories"
        >
          <button
            className={
              activeTab === 'artists'
                ? 'collection-tab active'
                : 'collection-tab'
            }
            onClick={() => setActiveTab('artists')}
            role="tab"
            aria-selected={activeTab === 'artists'}
          >
            <Users size={18} />
            Artists
            <span>{counts.artists}</span>
          </button>

          <button
            className={
              activeTab === 'albums'
                ? 'collection-tab active'
                : 'collection-tab'
            }
            onClick={() => setActiveTab('albums')}
            role="tab"
            aria-selected={activeTab === 'albums'}
          >
            <Disc3 size={18} />
            Albums
            <span>{counts.albums}</span>
          </button>

          <button
            className={
              activeTab === 'tracks'
                ? 'collection-tab active'
                : 'collection-tab'
            }
            onClick={() => setActiveTab('tracks')}
            role="tab"
            aria-selected={activeTab === 'tracks'}
          >
            <Music2 size={18} />
            Tracks
            <span>{counts.tracks}</span>
          </button>
        </div>

        {/* Collection items */}
        <div className="collection-content" role="tabpanel">
          <LibrarySectionHeader
            title={tabDetails.title}
            count={
              isLoading
                ? '…'
                : error
                  ? '—'
                  : `${tabDetails.count} ${
                      tabDetails.count === 1
                        ? tabDetails.singular
                        : tabDetails.plural
                    }`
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
            <EmptyState message="Loading your collection…" loading />
          ) : error ? (
            <EmptyState message={error} />
          ) : tabDetails.count === 0 ? (
            <EmptyState
              icon={
                activeTab === 'artists'
                  ? Users
                  : activeTab === 'albums'
                    ? Disc3
                    : Music2
              }
              title={`No ${tabDetails.plural} saved yet`}
              description={`Explore the music catalogue to add ${tabDetails.plural} to your collection.`}
            />
          ) : (
            <div className="library-list">
              {/* Display saved artists */}
              {activeTab === 'artists' &&
                collection.artists.map((artist) => (
                  <div className="stat-card" key={artist.id}>
                    <h3 className="artist-card-name">{artist.name}</h3>
                    <div className="library-card-actions">
                      <button
                        className="collection-remove-button"
                        onClick={() =>
                          handleRemove(`artist-${artist.id}`, () =>
                            removeArtist(artist.id),
                          )
                        }
                        disabled={removingItem === `artist-${artist.id}`}
                        aria-label={`Remove ${artist.name} from collection`}
                      >
                        <X size={16} />
                        {removingItem === `artist-${artist.id}`
                          ? 'Removing…'
                          : 'Remove'}
                      </button>
                    </div>
                  </div>
                ))}

              {/* Display saved albums */}
              {activeTab === 'albums' &&
                collection.albums.map((album) => {
                  const artist = artists.find(
                    (currentArtist) => currentArtist.id === album.artist_id,
                  )

                  return (
                    <div className="stat-card" key={album.id}>
                      <h3>{album.title}</h3>
                      <span className="album-card-artist">
                        {artist?.name ?? 'Unknown artist'}
                      </span>
                      <div className="library-card-actions">
                        <button
                          className="collection-remove-button"
                          onClick={() =>
                            handleRemove(`album-${album.id}`, () =>
                              removeAlbum(album.id),
                            )
                          }
                          disabled={removingItem === `album-${album.id}`}
                          aria-label={`Remove ${album.title} from collection`}
                        >
                          <X size={16} />
                          {removingItem === `album-${album.id}`
                            ? 'Removing…'
                            : 'Remove'}
                        </button>
                      </div>
                    </div>
                  )
                })}

              {/* Display saved tracks */}
              {activeTab === 'tracks' &&
                collection.tracks.map((track) => {
                  const album = albums.find(
                    (currentAlbum) => currentAlbum.id === track.album_id,
                  )

                  const artist = artists.find(
                    (currentArtist) => currentArtist.id === album?.artist_id,
                  )

                  return (
                    <div className="stat-card" key={track.id}>
                      <h3>{track.title}</h3>
                      <span className="album-card-artist">
                        {album?.title ?? 'Unknown album'}
                        {artist ? ` · ${artist.name}` : ''}
                        {' · '}
                        {formatDuration(track.duration)}
                      </span>
                      <div className="library-card-actions">
                        <button
                          className="collection-remove-button"
                          onClick={() =>
                            handleRemove(`track-${track.id}`, () =>
                              removeTrack(track.id),
                            )
                          }
                          disabled={removingItem === `track-${track.id}`}
                          aria-label={`Remove ${track.title} from collection`}
                        >
                          <X size={16} />
                          {removingItem === `track-${track.id}`
                            ? 'Removing…'
                            : 'Remove'}
                        </button>
                      </div>
                    </div>
                  )
                })}
            </div>
          )}
        </div>
      </section>
    </>
  )
}

export default MyCollectionPage
