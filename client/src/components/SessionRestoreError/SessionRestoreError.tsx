import { AlertCircle } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'
import './SessionRestoreError.css'

function SessionRestoreError() {
  const navigate = useNavigate()
  const { retrySessionRestore, dismissRestoreError } = useAuth()

  function handleReturnToLogin() {
    dismissRestoreError()
    navigate('/login', { replace: true })
  }

  return (
    <main className="session-restore-error">
      <div className="session-restore-error-content">
        <div className="session-restore-error-icon">
          <AlertCircle size={32} />
        </div>

        <h1>Unable to restore your session</h1>

        <p>
          The server may be temporarily unavailable. Check your connection and
          try again.
        </p>

        <div className="session-restore-error-actions">
          <button type="button" onClick={retrySessionRestore}>
            Try Again
          </button>

          <button
            type="button"
            className="session-restore-error-secondary"
            onClick={handleReturnToLogin}
          >
            Return to Login
          </button>
        </div>
      </div>
    </main>
  )
}

export default SessionRestoreError
