import { Link } from 'react-router-dom'
import { FileQuestion, Music2 } from 'lucide-react'
import { useAuth } from '../hooks/useAuth'
import '../styles/not-found.css'

interface NotFoundPageProps {
  type: 'profile' | 'page'
}

// Displays a not-found page for missing profiles or application routes.
function NotFoundPage({ type }: NotFoundPageProps) {
  const { user } = useAuth()
  const isProfile = type === 'profile'

  return (
    <main className="not-found-page">
      <div className="not-found-content">
        <div className="not-found-icon">
          {isProfile ? (
            <Music2 size={36} aria-hidden="true" />
          ) : (
            <FileQuestion size={36} aria-hidden="true" />
          )}
        </div>

        <span className="not-found-eyebrow">404 ERROR</span>

        <h1>{isProfile ? 'Profile not found' : 'Page not found'}</h1>

        <p>
          {isProfile
            ? "This profile doesn't exist or may have been moved."
            : "The page you're looking for doesn't exist or may have been moved."}
        </p>

        <div className="not-found-actions">
          <Link to="/" className="not-found-home-button">
            Back to Home
          </Link>

          {user && (
            <Link to="/dashboard" className="not-found-dashboard-link">
              Back to Dashboard
            </Link>
          )}
        </div>
      </div>
    </main>
  )
}

export default NotFoundPage
