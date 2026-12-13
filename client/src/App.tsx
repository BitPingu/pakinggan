import { useEffect, useState } from 'react'
import { Navigate, Outlet, Route, Routes } from 'react-router-dom'
import LibraryProvider from './context/LibraryContext'
import AppLayout from './components/AppLayout/AppLayout'
import EmptyState from './components/EmptyState/EmptyState'
import { useAuth } from './hooks/useAuth'
import DashboardPage from './pages/DashboardPage'
import ExplorePage from './pages/ExplorePage'
import MyCollectionPage from './pages/MyCollectionPage'
import ArtistsPage from './pages/ArtistsPage'
import AlbumsPage from './pages/AlbumsPage'
import TracksPage from './pages/TracksPage'
import LoginPage from './pages/LoginPage'
import RegisterPage from './pages/RegisterPage'
import ForgotPasswordPage from './pages/ForgotPasswordPage'
import ResetPasswordPage from './pages/ResetPasswordPage'
import SettingsPage from './pages/SettingsPage'
import ListeningHistoryPage from './pages/ListeningHistoryPage'
import NowPlayingPage from './pages/NowPlayingPage'
import LandingPage from './pages/LandingPage'
import PublicProfilePage from './pages/PublicProfilePage'
import NotFoundPage from './pages/NotFoundPage'
import './App.css'

// Warns the user when their session is close to expiring from inactivity.
function SessionExpiryNotice() {
  const { user, inactivityExpiresAt, logout } = useAuth()

  // Tracks the current time so the countdown updates every second.
  const [now, setNow] = useState<number | null>(null)

  // Updates the countdown while an inactivity expiration is active.
  useEffect(() => {
    if (!user || !inactivityExpiresAt) return

    // Updates the countdown every second.
    const intervalId = setInterval(() => {
      setNow(Date.now())
    }, 1000)

    return () => clearInterval(intervalId)
  }, [user, inactivityExpiresAt])

  // Calculates the remaining time before the session expires.
  const remainingMs =
    inactivityExpiresAt && now !== null
      ? Date.parse(inactivityExpiresAt) - now
      : null

  // Logs the user out when the inactivity expiration is reached.
  useEffect(() => {
    if (user && remainingMs !== null && remainingMs <= 0) {
      logout()
    }
  }, [user, remainingMs, logout])

  // Shows the warning only during the final five minutes.
  if (
    !user ||
    remainingMs === null ||
    remainingMs <= 0 ||
    remainingMs > 5 * 60 * 1000
  ) {
    return null
  }

  // Formats the remaining time as minutes and seconds.
  const totalSeconds = Math.ceil(remainingMs / 1000)
  const minutes = Math.floor(totalSeconds / 60)
  const seconds = totalSeconds % 60
  const countdown = `${minutes}:${String(seconds).padStart(2, '0')}`

  return (
    <div className="session-expiry-notice" role="status" aria-live="polite">
      Your session will expire in {countdown} due to inactivity. Interact with
      the application to stay signed in.
    </div>
  )
}

// Protects application pages from unauthenticated access.
function ProtectedLayout() {
  const { user, isLoading } = useAuth()

  if (isLoading) {
    return (
      <div className="app-loading-screen">
        <EmptyState message="Getting your music ready..." loading />
      </div>
    )
  }

  if (!user) {
    return <Navigate to="/" replace />
  }

  return (
    <LibraryProvider>
      <AppLayout>
        <Outlet />
      </AppLayout>
    </LibraryProvider>
  )
}

// Defines the application's routes and page components.
function App() {
  const { user, isLoading, restoreError, retrySessionRestore } = useAuth()

  if (isLoading) {
    return (
      <div className="app-loading-screen">
        <EmptyState message="Getting your music ready..." loading />
      </div>
    )
  }

  if (restoreError) {
    return (
      <div className="empty-state">
        <h3>Unable to restore your session</h3>
        <p>
          The server may be temporarily unavailable. Check your connection and
          try again.
        </p>
        <button onClick={retrySessionRestore}>Try Again</button>
      </div>
    )
  }

  return (
    <>
      <SessionExpiryNotice />
      <Routes>
        {/* Public landing page */}
        <Route path="/" element={<LandingPage />} />

        {/* Authentication pages */}
        <Route
          path="/login"
          element={user ? <Navigate to="/dashboard" replace /> : <LoginPage />}
        />
        <Route
          path="/register"
          element={
            user ? <Navigate to="/dashboard" replace /> : <RegisterPage />
          }
        />
        <Route
          path="/forgot-password"
          element={
            user ? <Navigate to="/dashboard" replace /> : <ForgotPasswordPage />
          }
        />
        <Route
          path="/reset-password"
          element={
            user ? <Navigate to="/dashboard" replace /> : <ResetPasswordPage />
          }
        />

        {/* Protected application pages */}
        <Route element={<ProtectedLayout />}>
          <Route path="/dashboard" element={<DashboardPage />} />

          {/* Shared music catalogue */}
          <Route path="/explore" element={<ExplorePage />} />
          <Route path="/artists" element={<ArtistsPage />} />
          <Route path="/albums" element={<AlbumsPage />} />
          <Route path="/tracks" element={<TracksPage />} />

          {/* Personal music collection */}
          <Route path="/library" element={<MyCollectionPage />} />

          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/history" element={<ListeningHistoryPage />} />
          <Route path="/now-playing" element={<NowPlayingPage />} />
        </Route>

        {/* Public music profiles */}
        <Route path="/user/:username" element={<PublicProfilePage />} />

        {/* Display a not-found page for unknown routes */}
        <Route path="*" element={<NotFoundPage type="page" />} />
      </Routes>
    </>
  )
}

export default App
