import { Link, useParams } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'
import { Disc3, Music2 } from 'lucide-react'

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

// Displays a public music profile.
function PublicProfilePage() {
  const { username } = useParams<{ username: string }>()
  const { user } = useAuth()

  return (
    <main className="public-profile-page">
      {user && (
        <Link to="/dashboard" className="public-profile-back">
          ← Back to Dashboard
        </Link>
      )}
      {/* Public profile header */}
      <header className="public-profile-header">
        <div className="public-profile-avatar">
          {username?.charAt(0).toUpperCase() ?? '?'}
        </div>

        <div className="public-profile-info">
          <span className="public-profile-eyebrow">MUSIC PROFILE</span>
          <h1>{username ?? 'Unknown user'}</h1>
          <p className="public-profile-username">@{username}</p>
          <p className="public-profile-bio">
            A little space for the music I enjoy.
          </p>
        </div>
      </header>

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
    </main>
  )
}

export default PublicProfilePage
