import { useEffect, useState } from 'react'
import { getNowPlaying } from '../api/lastfm'
import type { LastFMTrack, NowPlayingMetadata } from '../types/lastfm'
import { useCollection } from '../hooks/useCollection'
import type { Track } from '../types/music'
import CollectionButton from '../components/CollectionButton/CollectionButton'
import PageHeader from '../components/PageHeader/PageHeader'
import EmptyState from '../components/EmptyState/EmptyState'
import '../styles/now-playing.css'

// Displays the immersive Now Playing experience.
function NowPlayingPage() {
  // Stores the currently playing track and its supplementary metadata.
  const [nowPlaying, setNowPlaying] = useState<LastFMTrack | null>(null)
  const [metadata, setMetadata] = useState<NowPlayingMetadata | null>(null)

  // Tracks the loading and error states of the current track request.
  const [isLoading, setIsLoading] = useState(true)
  const [hasError, setHasError] = useState(false)

  // Identifies the current track for rendering updates.
  const trackKey = nowPlaying ? `${nowPlaying.artist}-${nowPlaying.name}` : ''

  // Retrieves the user's personal music collection and update functions.
  const {
    collection,
    isLoading: isCollectionLoading,
    addTrack,
    removeTrack,
  } = useCollection()

  // Tracks whether the current track is being added or removed.
  const [isProcessing, setIsProcessing] = useState(false)

  // Stores errors returned by collection actions.
  const [actionError, setActionError] = useState<string | null>(null)

  // Converts the current track metadata into a catalogue track.
  const libraryTrack: Track | null = metadata
    ? {
        id: metadata.track.id,
        title: metadata.track.title,
        duration: metadata.track.duration,
        artist_id: metadata.track.artist_id,
        album_id: metadata.track.album_id,
      }
    : null

  // Checks whether the currently playing track is already saved.
  const isSaved = libraryTrack
    ? collection.tracks.some((track) => track.id === libraryTrack.id)
    : false

  // Adds or removes the currently playing track from the personal collection.
  async function handleCollectionToggle() {
    if (!libraryTrack) return

    setIsProcessing(true)
    setActionError(null)

    try {
      // Updates the personal collection based on the current saved state.
      if (isSaved) {
        await removeTrack(libraryTrack.id)
      } else {
        await addTrack(libraryTrack)
      }
    } catch (error) {
      // Displays an error if the collection update fails.
      setActionError(
        error instanceof Error
          ? error.message
          : 'Unable to update your collection.',
      )
    } finally {
      // Resets the processing state after the operation completes.
      setIsProcessing(false)
    }
  }

  // Fetches the currently playing track from Last.fm.
  useEffect(() => {
    let isMounted = true
    let isFetching = false

    // Retrieves the latest track and metadata from Last.fm.
    async function fetchNowPlaying() {
      // Prevents overlapping requests.
      if (isFetching) return

      isFetching = true

      try {
        const result = await getNowPlaying()

        // Updates the track information if the component is still mounted.
        if (isMounted) {
          setNowPlaying(result.track?.nowplaying ? result.track : null)
          setMetadata(result.track?.nowplaying ? result.metadata : null)
          setHasError(false)
        }
      } catch {
        // Displays an error if the request fails.
        if (isMounted) {
          setHasError(true)
        }
      } finally {
        // Allows subsequent requests to execute.
        isFetching = false

        if (isMounted) {
          setIsLoading(false)
        }
      }
    }

    // Fetches the current track immediately and refreshes every 15 seconds.
    fetchNowPlaying()
    const interval = setInterval(fetchNowPlaying, 15000)

    // Stops polling when the component unmounts.
    return () => {
      isMounted = false
      clearInterval(interval)
    }
  }, [])

  return (
    <div className="now-playing-page">
      {/* Ambient visualizer background */}
      {nowPlaying && (
        <div className="ambient-background" aria-hidden="true">
          <div className="visualizer-orb visualizer-orb-one" />
          <div className="visualizer-orb visualizer-orb-two" />
          <div className="visualizer-orb visualizer-orb-three" />
        </div>
      )}

      {/* Now Playing page heading */}
      <PageHeader
        eyebrow="LISTENING"
        title="Now Playing"
        description="Discover more about the music you're listening to."
      />

      {/* Main listening experience */}
      <section className="listening-experience">
        {isLoading ? (
          <EmptyState message="Loading current track…" loading />
        ) : nowPlaying ? (
          <div className="listening-track" key={trackKey}>
            {/* Currently playing track artwork */}
            <div className="listening-artwork-container">
              {nowPlaying.image && (
                <img
                  src={nowPlaying.image}
                  alt=""
                  aria-hidden="true"
                  className="listening-artwork-glow"
                />
              )}
              {nowPlaying.image ? (
                <img
                  src={nowPlaying.image}
                  alt={`${nowPlaying.album ?? nowPlaying.name} album artwork`}
                  className="listening-artwork"
                />
              ) : (
                <div
                  className="listening-artwork"
                  role="img"
                  aria-label="Album artwork unavailable"
                />
              )}
            </div>

            {/* Currently playing track information */}
            <div className="listening-track-info">
              <span className="listening-status">
                <span className="now-playing-dot" />
                NOW PLAYING
              </span>

              <h2>{nowPlaying.name}</h2>
              <p className="listening-artist">{nowPlaying.artist}</p>

              {nowPlaying.album && (
                <p className="listening-album">{nowPlaying.album}</p>
              )}

              {/* Personal collection action */}
              {libraryTrack && (
                <CollectionButton
                  isSaved={isSaved}
                  isLoading={isCollectionLoading || isProcessing}
                  onClick={handleCollectionToggle}
                />
              )}

              {/* Displays collection action errors */}
              {actionError && (
                <p className="form-error" role="alert">
                  {actionError}
                </p>
              )}
            </div>
          </div>
        ) : (
          <div className="listening-empty-state">
            {/* Displays a message when no track is currently playing */}
            <p>
              {hasError
                ? 'Unable to retrieve your currently playing track.'
                : 'Nothing is playing right now.'}
            </p>
            <span>
              {hasError
                ? 'Please try again in a moment.'
                : 'Start listening on a connected music player and your track will appear here.'}
            </span>
          </div>
        )}
      </section>

      {/* Song information */}
      {nowPlaying && (
        <section className="now-playing-section">
          <h2>About This Track</h2>

          {/* Track genres, release date, and duration */}
          <div className="track-metadata">
            <div className="metadata-item">
              <span className="metadata-label">Genres</span>
              <div className="metadata-genres">
                {(metadata?.track.genres.length
                  ? metadata.track.genres
                  : metadata?.album?.genres.length
                    ? metadata.album.genres
                    : (metadata?.artist.genres ?? [])
                ).map((genre) => (
                  <span className="metadata-genre" key={genre}>
                    {genre}
                  </span>
                ))}
              </div>
            </div>

            <div className="metadata-item">
              <span className="metadata-label">Release Date</span>
              <span className="metadata-value">
                {metadata?.album?.release_date
                  ? new Date(
                      `${metadata.album.release_date}T00:00:00`,
                    ).toLocaleDateString('en-CA', {
                      year: 'numeric',
                      month: 'long',
                      day: 'numeric',
                    })
                  : 'Unknown'}
              </span>
            </div>

            <div className="metadata-item">
              <span className="metadata-label">Duration</span>
              <span className="metadata-value">
                {metadata?.track.duration != null
                  ? (() => {
                      const totalSeconds = Math.floor(
                        metadata.track.duration / 1000,
                      )
                      const minutes = Math.floor(totalSeconds / 60)
                      const seconds = String(totalSeconds % 60).padStart(2, '0')

                      return `${minutes}:${seconds}`
                    })()
                  : 'Unknown'}
              </span>
            </div>
          </div>

          {/* Track description */}
          <div className="track-about">
            <h3>About</h3>
            <p>{metadata?.track.description ?? 'No description available.'}</p>
          </div>

          {/* Artist biography and genre information */}
          <div className="artist-section">
            <h2>About the Artist</h2>

            <div className="artist-card">
              {metadata?.artist.image_url && (
                <img
                  src={metadata.artist.image_url}
                  alt={`${nowPlaying.artist} portrait`}
                  className="artist-image"
                />
              )}

              <div className="artist-info">
                <h3>{nowPlaying.artist}</h3>

                <p>
                  {metadata?.artist.biography ??
                    'No artist biography available.'}
                </p>

                <div className="artist-genres">
                  {(metadata?.artist.genres ?? []).map((genre) => (
                    <span className="metadata-genre" key={genre}>
                      {genre}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </section>
      )}
    </div>
  )
}

export default NowPlayingPage
