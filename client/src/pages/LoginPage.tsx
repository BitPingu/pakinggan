import { useState, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'
import EmptyState from '../components/EmptyState/EmptyState'
import { ApiError } from '../api/request'
import Brand from '../components/Brand/Brand'

// Allows users to authenticate with their pakinggan account.
function LoginPage() {
  const { user, login, isLoading } = useAuth()
  const navigate = useNavigate()

  // Tracks form inputs, submission status, and authentication errors.
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  // Authenticates the user and redirects to the dashboard.
  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    setIsSubmitting(true)

    try {
      await login(username, password)
      navigate('/dashboard')
    } catch (error) {
      if (error instanceof ApiError && error.status === 429) {
        setError('Too many login attempts. Please try again later.')
      } else {
        setError('Invalid username or password.')
      }
    } finally {
      setIsSubmitting(false)
    }
  }

  if (isLoading) {
    return <EmptyState message="Loading..." loading />
  }

  if (user) {
    return <Navigate to="/dashboard" replace />
  }

  return (
    <main className="login-page">
      <div className="login-container">
        <Brand />
        <form className="login-form" onSubmit={handleSubmit}>
          <h1>Welcome back</h1>
          <p className="login-description">Log in to your pakinggan account.</p>

          <label htmlFor="username">Username</label>
          <input
            id="username"
            type="text"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            autoComplete="username"
            required
          />

          <label htmlFor="password">Password</label>
          <input
            id="password"
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
            required
          />

          <div className="forgot-password-link">
            <Link to="/forgot-password">Forgot password?</Link>
          </div>

          {error && <p className="form-error">{error}</p>}

          <button
            type="submit"
            disabled={isSubmitting || !username.trim() || !password}
          >
            {isSubmitting ? 'Logging in...' : 'Log in'}
          </button>

          <p className="login-description">
            Don't have an account? <Link to="/register">Create an account</Link>
          </p>
        </form>
      </div>
    </main>
  )
}

export default LoginPage
