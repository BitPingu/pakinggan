import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ApiError } from '../api/request'
import { getPublicProfile } from '../api/auth'
import type { PublicProfile } from '../types/user'
import { useAuth } from '../hooks/useAuth'
import { Disc3, Music2 } from 'lucide-react'
import NotFoundPage from './NotFoundPage'
import Brand from '../components/Brand/Brand'

// Temporary profile content for the public profile template.
const favouriteArtists = [
  { id: 1, name: 'Artist One', description: 'Favourite artist' },
  { id: 2, name: 'Artist Two', description: 'Favourite artist' },
  { id: 3, name: 'Artist Three', description: 'Favourite artist' },
]

const recentTracks = [
  { id: 1, title: 'Track One', artist: 'Artist One', album: 'Album One' },
  { id: 2, title: 'Track Two', artist: 'Artist Two', album: 'Album Two' },
  { id: 3, title: 'Track Three', artist: 'Artist Three', album: 'Album Three' },
]

const favouriteAlbums = [
  { id: 1, title: 'Album One', artist: 'Artist One' },
  { id: 2, title: 'Album Two', artist: 'Artist Two' },
  { id: 3, title: 'Album Three', artist: 'Artist Three' },
  { id: 4, title: 'Album Four', artist: 'Artist Four' },
]

const lastListenedTrack = {
  title: 'Track One',
  artist: 'Artist One',
  album: 'Album One',
}

// Displays a public music profile.
function PublicProfilePage() {
  const { username } = useParams<{ username: string }>()
  const { user } = useAuth()

  const [profile, setProfile] = useState<PublicProfile | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!username) {
      return
    }

    const currentUsername: string = username

    async function fetchProfile() {
      setLoading(true)
      setError(null)

      try {
        const data = await getPublicProfile(currentUsername)
        setProfile(data)
      } catch (err) {
        if (err instanceof ApiError && err.status === 404) {
          setError('Public profile not found.')
        } else {
          setError('Unable to load this profile. Please try again later.')
        }
      } finally {
        setLoading(false)
      }
    }

    fetchProfile()
  }, [username])

  if (!username) {
    return <NotFoundPage type="profile" />
  }

  if (loading) {
    return (
      <main className="public-profile-page">
        <p>Loading profile...</p>
      </main>
    )
  }

  if (error === 'Public profile not found.' || (!error && !profile)) {
    return <NotFoundPage type="profile" />
  }

  if (error || !profile) {
    return (
      <main className="public-profile-page">
        <p>{error ?? 'Unable to load this profile.'}</p>
      </main>
    )
  }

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
        <section className="public-profile-header">
          <div className="public-profile-avatar">
            {profile.username.charAt(0).toUpperCase()}
          </div>

          <div className="public-profile-info">
            <span className="public-profile-eyebrow">MUSIC PROFILE</span>
            <h1>{profile.username}</h1>
            <p className="public-profile-username">@{profile.username}</p>
            <p className="public-profile-bio">
              A little space for the music I enjoy.
            </p>
          </div>
        </section>

        {/* Last listened track */}
        <section className="public-profile-listening">
          <div className="public-profile-listening-heading">
            <span className="public-profile-eyebrow">LAST LISTENED</span>
          </div>

          <div className="public-profile-listening-track">
            <div className="public-profile-listening-art">
              <Disc3 size={40} aria-hidden="true" />
            </div>

            <div className="public-profile-listening-info">
              <h2>{lastListenedTrack.title}</h2>
              <p>{lastListenedTrack.artist}</p>
              <span>{lastListenedTrack.album}</span>
            </div>
          </div>
        </section>

        {/* Favourite artists */}
        <section className="public-profile-section">
          <h2>Favourite Artists</h2>

          <div className="public-profile-artist-grid">
            {favouriteArtists.map((artist) => (
              <article className="public-profile-artist-card" key={artist.id}>
                <div className="public-profile-art-placeholder">
                  <Music2 size={28} aria-hidden="true" />
                </div>
                <h3>{artist.name}</h3>
                <p>{artist.description}</p>
              </article>
            ))}
          </div>
        </section>

        {/* Recently played tracks */}
        <section className="public-profile-section">
          <h2>Recently Played</h2>

          <div className="public-profile-track-list">
            {recentTracks.map((track) => (
              <article className="public-profile-track" key={track.id}>
                <div className="public-profile-track-art">
                  <Disc3 size={22} aria-hidden="true" />
                </div>

                <div className="public-profile-track-info">
                  <h3>{track.title}</h3>
                  <p>
                    {track.artist} · {track.album}
                  </p>
                </div>
              </article>
            ))}
          </div>
        </section>

        {/* Favourite albums */}
        <section className="public-profile-section">
          <h2>Favourite Albums</h2>

          <div className="public-profile-album-grid">
            {favouriteAlbums.map((album) => (
              <article className="public-profile-album-card" key={album.id}>
                <div className="public-profile-album-art">
                  <Disc3 size={36} aria-hidden="true" />
                </div>
                <h3>{album.title}</h3>
                <p>{album.artist}</p>
              </article>
            ))}
          </div>
        </section>
      </div>

      <footer className="public-profile-footer">Pakinggan mo na!</footer>
    </main>
  )
}

export default PublicProfilePage
