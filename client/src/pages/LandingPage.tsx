import { ArrowRight, Disc3, History, Music2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'
import Brand from '../components/Brand/Brand'

// Displays the public landing page.
function LandingPage() {
  // Retrieves authentication state and the logout function.
  const { user, isLoading, logout } = useAuth()

  // Confirms logout before clearing the session.
  function handleLogout() {
    const confirmed = window.confirm(
      'Are you sure you want to log out of your account?',
    )

    if (confirmed) {
      logout()
    }
  }

  return (
    <main className="landing-page">
      {/* Provides navigation based on the user's authentication state. */}
      <header className="landing-header">
        <Brand />

        <nav className="landing-nav" aria-label="Main navigation">
          {isLoading ? null : user ? (
            <>
              <Link to="/dashboard" className="landing-signup">
                Dashboard
              </Link>
              <button
                type="button"
                className="landing-login"
                onClick={handleLogout}
              >
                Log out
              </button>
            </>
          ) : (
            <>
              <Link to="/login" className="landing-login">
                Log in
              </Link>
              <Link to="/register" className="landing-signup">
                Get started
              </Link>
            </>
          )}
        </nav>
      </header>

      {/* Introduces the app and directs users to the appropriate next step. */}
      <section className="landing-hero">
        <div className="landing-hero-content">
          <span className="landing-eyebrow">YOUR PERSONAL MUSIC SPACE</span>

          <h1>Pakinggan mo na!</h1>

          <p>
            Build your music library, keep track of what you listen to, and
            discover the music that you love.
          </p>

          {/* Shows registration links or dashboard navigation based on authentication. */}
          <div className="landing-hero-actions">
            {isLoading ? null : user ? (
              <Link to="/dashboard" className="landing-primary-button">
                Go to dashboard
                <ArrowRight size={18} aria-hidden="true" />
              </Link>
            ) : (
              <>
                <Link to="/register" className="landing-primary-button">
                  Get started
                  <ArrowRight size={18} aria-hidden="true" />
                </Link>

                <Link to="/login" className="landing-secondary-link">
                  Already have an account?
                </Link>
              </>
            )}
          </div>
        </div>

        {/* Displays decorative music artwork alongside the hero content. */}
        <div className="landing-hero-visual" aria-hidden="true">
          <div className="landing-artwork-card landing-artwork-back">
            <Disc3 size={72} strokeWidth={1} />
          </div>
          <div className="landing-artwork-card landing-artwork-front">
            <Music2 size={88} strokeWidth={1} />
          </div>
        </div>
      </section>

      {/* Highlights the main features available */}
      <section className="landing-features">
        <div className="landing-section-heading">
          <span className="landing-eyebrow">MADE FOR YOUR MUSIC</span>
          <h2>More than just listening.</h2>
          <p>
            A place to keep up with your listening and stay connected to the
            music you enjoy.
          </p>
        </div>

        <div className="landing-feature-grid">
          <article className="landing-feature-card">
            <History size={24} aria-hidden="true" />
            <h3>Your listening history</h3>
            <p>
              Look back on the tracks you've listened to and revisit your
              musical journey.
            </p>
          </article>

          <article className="landing-feature-card">
            <Disc3 size={24} aria-hidden="true" />
            <h3>Explore your music</h3>
            <p>Browse artists, albums, and tracks in one place.</p>
          </article>

          <article className="landing-feature-card">
            <Music2 size={24} aria-hidden="true" />
            <h3>Connect with Last.fm</h3>
            <p>
              Connect your Last.fm account to bring your listening activity
              together.
            </p>
          </article>
        </div>
      </section>

      {/* Provides a final call to action tailored to the authentication state. */}
      <section className="landing-cta">
        {isLoading ? null : user ? (
          <>
            <h2>Keep the music playing.</h2>
            <p>See what you've been listening to lately.</p>
            <Link to="/dashboard" className="landing-primary-button">
              Go to dashboard
              <ArrowRight size={18} aria-hidden="true" />
            </Link>
          </>
        ) : (
          <>
            <h2>Start your listening journey.</h2>
            <p>Create an account and build your own music profile.</p>
            <Link to="/register" className="landing-primary-button">
              Create your account
              <ArrowRight size={18} aria-hidden="true" />
            </Link>
          </>
        )}
      </section>

      {/* Displays the landing page footer and copyright information. */}
      <footer className="landing-footer">
        <a
          href="https://gavin-eugenio.onrender.com"
          target="_blank"
          rel="noopener noreferrer"
        >
          © {new Date().getFullYear()} Gavin Eugenio
        </a>
        <span>Pakinggan mo na!</span>
      </footer>
    </main>
  )
}

export default LandingPage
