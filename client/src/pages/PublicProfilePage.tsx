import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ApiError } from '../api/request'
import { getPublicProfile } from '../api/auth'
import type { PublicProfile } from '../types/user'
import { useAuth } from '../hooks/useAuth'
import { Disc3, Music2, Share2 } from 'lucide-react'
import NotFoundPage from './NotFoundPage'
import AppLoadingScreen from '../components/AppLoadingScreen/AppLoadingScreen'
import Brand from '../components/Brand/Brand'

// Temporary profile content for the public profile template.
const favouriteArtists = [
  { id: 1, name: 'Artist One', description: 'Favourite artist' },
  { id: 2, name: 'Artist Two', description: 'Favourite artist' },
  { id: 3, name: 'Artist Three', description: 'Favourite artist' },
]

const favouriteAlbums = [
  { id: 1, title: 'Album One', artist: 'Artist One' },
  { id: 2, title: 'Album Two', artist: 'Artist Two' },
  { id: 3, title: 'Album Three', artist: 'Artist Three' },
  { id: 4, title: 'Album Four', artist: 'Artist Four' },
]

// Displays a public music profile.
function PublicProfilePage() {
  const { username } = useParams<{ username: string }>()
  const { user } = useAuth()

  // Stores the fetched public profile and its loading state.
  const [profile, setProfile] = useState<PublicProfile | null>(null)
  const [loading, setLoading] = useState(true)

  // Stores errors encountered while fetching the public profile.
  const [error, setError] = useState<string | null>(null)

  // Tracks the result of copying the public profile link.
  const [shareMessage, setShareMessage] = useState('')

  // Copies the current public profile URL to the clipboard.
  async function handleShare() {
    const profileUrl = window.location.href

    try {
      // Uses the Clipboard API when available in a secure context.
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(profileUrl)
      } else {
        // Falls back to copying through a temporary text area.
        const textArea = document.createElement('textarea')
        textArea.value = profileUrl
        textArea.style.position = 'fixed'
        textArea.style.left = '-9999px'
        textArea.setAttribute('readonly', '')

        document.body.appendChild(textArea)

        try {
          textArea.select()

          const copied = document.execCommand('copy')

          if (!copied) {
            throw new Error('Clipboard copy failed.')
          }
        } finally {
          document.body.removeChild(textArea)
        }
      }

      setShareMessage('Link copied!')
    } catch {
      setShareMessage('Unable to copy link.')
    }
  }

  // Fetches the public profile whenever the username changes.
  useEffect(() => {
    if (!username) {
      return
    }

    const currentUsername: string = username

    async function fetchProfile() {
      setLoading(true)
      setError(null)
      setShareMessage('')

      try {
        // Retrieves the requested public profile from the API.
        const data = await getPublicProfile(currentUsername)
        setProfile(data)
      } catch (err) {
        // Handles missing profiles separately from other request errors.
        if (err instanceof ApiError && err.status === 404) {
          setError('Public profile not found.')
        } else {
          setError('Unable to load this profile. Please try again later.')
        }
      } finally {
        // Ends the loading state after the request completes.
        setLoading(false)
      }
    }

    fetchProfile()
  }, [username])

  // Displays a not-found page when no username is provided.
  if (!username) {
    return <NotFoundPage type="profile" />
  }

  // Displays a loading screen while retrieving the profile.
  if (loading) {
    return <AppLoadingScreen message="Loading profile..." />
  }

  // Displays a not-found page when the requested profile does not exist.
  if (error === 'Public profile not found.' || (!error && !profile)) {
    return <NotFoundPage type="profile" />
  }

  // Displays a fallback message when another request error occurs.
  if (error || !profile) {
    return (
      <main className="public-profile-page">
        <p>{error ?? 'Unable to load this profile.'}</p>
      </main>
    )
  }

  // Retrieves the most recently played track, if available.
  const lastListenedTrack = profile.recent_tracks[0] ?? null

  return (
    <main className="public-profile-page">
      {/* Public profile navigation */}
      <header className="public-profile-nav">
        <Brand />

        <nav
          className="public-profile-nav-actions"
          aria-label="Main navigation"
        >
          {user ? (
            <Link to="/dashboard" className="public-profile-nav-link">
              Back to Dashboard
            </Link>
          ) : (
            <>
              <Link to="/login" className="public-profile-nav-link">
                Log in
              </Link>
              <Link to="/register" className="public-profile-nav-button">
                Join pakinggan
              </Link>
            </>
          )}
        </nav>
      </header>

      {/* Public profile card */}
      <div className="public-profile-card">
        {/* Profile header */}
        <header className="public-profile-header">
          <span className="public-profile-eyebrow">MUSIC PROFILE</span>

          {/* Displays the user's profile initial */}
          <div className="public-profile-avatar">
            {profile.username.charAt(0).toUpperCase()}
          </div>

          {/* Displays the username and profile sharing action */}
          <div className="public-profile-info">
            <h1>{profile.username}</h1>

            <div className="public-profile-username-row">
              <p className="public-profile-username">@{profile.username}</p>

              {/* Copies the public profile link */}
              <button
                type="button"
                className="public-profile-share-button"
                onClick={handleShare}
                aria-label="Copy profile link"
                title="Copy profile link"
              >
                <Share2 size={18} aria-hidden="true" />
              </button>
            </div>

            {/* Displays feedback after attempting to copy the link */}
            {shareMessage && (
              <span className="public-profile-share-message" role="status">
                {shareMessage}
              </span>
            )}
          </div>
        </header>

        {/* Last listened track */}
        <section className="public-profile-listening">
          <div className="public-profile-listening-heading">
            <span className="public-profile-eyebrow">LAST LISTENED</span>
          </div>

          {lastListenedTrack ? (
            <div className="public-profile-listening-track">
              <div className="public-profile-listening-art">
                {lastListenedTrack.album_image_url ? (
                  <img
                    src={lastListenedTrack.album_image_url}
                    alt={`${lastListenedTrack.album ?? lastListenedTrack.title} artwork`}
                    style={{
                      width: '100%',
                      height: '100%',
                      objectFit: 'cover',
                    }}
                  />
                ) : (
                  <Disc3 size={40} aria-hidden="true" />
                )}
              </div>

              <div className="public-profile-listening-info">
                <h2>{lastListenedTrack.title}</h2>
                <p>{lastListenedTrack.artist}</p>
                {lastListenedTrack.album && (
                  <span>{lastListenedTrack.album}</span>
                )}
              </div>
            </div>
          ) : (
            <p>No listening history yet.</p>
          )}
        </section>

        {/* Recently played tracks */}
        <section className="public-profile-section">
          <h2>Recently Played</h2>

          <div className="public-profile-track-list">
            {profile.recent_tracks.length > 0 ? (
              profile.recent_tracks.map((track) => (
                <article
                  className="public-profile-track"
                  key={`${track.title}-${track.artist}-${track.played_at}`}
                >
                  <div className="public-profile-track-art">
                    {track.album_image_url ? (
                      <img
                        src={track.album_image_url}
                        alt={`${track.album ?? track.title} artwork`}
                        style={{
                          width: '100%',
                          height: '100%',
                          objectFit: 'cover',
                        }}
                      />
                    ) : (
                      <Disc3 size={22} aria-hidden="true" />
                    )}
                  </div>

                  <div className="public-profile-track-info">
                    <h3>{track.title}</h3>
                    <p>
                      {track.album
                        ? `${track.artist} · ${track.album}`
                        : track.artist}
                    </p>
                  </div>
                </article>
              ))
            ) : (
              <p>No recently played tracks.</p>
            )}
          </div>
        </section>

        {/* Favourite music */}
        <div className="public-profile-favourites">
          {/* Favourite artists */}
          <section className="public-profile-section">
            <h2>Favourite Artists</h2>
            <div className="public-profile-artist-grid">
              {favouriteArtists.slice(0, 3).map((artist) => (
                <article className="public-profile-artist-card" key={artist.id}>
                  <div className="public-profile-art-placeholder">
                    <Music2 size={20} aria-hidden="true" />
                  </div>
                  <div className="public-profile-favourite-info">
                    <h3>{artist.name}</h3>
                    <p>{artist.description}</p>
                  </div>
                </article>
              ))}
            </div>
          </section>

          {/* Favourite albums */}
          <section className="public-profile-section">
            <h2>Favourite Albums</h2>
            <div className="public-profile-album-grid">
              {favouriteAlbums.slice(0, 3).map((album) => (
                <article className="public-profile-album-card" key={album.id}>
                  <div className="public-profile-album-art">
                    <Disc3 size={20} aria-hidden="true" />
                  </div>
                  <div className="public-profile-favourite-info">
                    <h3>{album.title}</h3>
                    <p>{album.artist}</p>
                  </div>
                </article>
              ))}
            </div>
          </section>
        </div>
      </div>

      {/* Public profile footer */}
      <footer className="public-profile-footer">Pakinggan mo na!</footer>
    </main>
  )
}

export default PublicProfilePage
