import { useEffect, useRef, useState, type ReactNode } from 'react'
import {
  changeEmail as changeEmailRequest,
  changePassword as changePasswordRequest,
  changeUsername as changeUsernameRequest,
  deleteAccount as deleteAccountRequest,
  getCurrentUser,
  loginUser,
  logoutUser,
  recordActivity,
  registerUser,
} from '../api/auth'
import type { User } from '../types/user'
import { ApiError } from '../api/request'
import {
  setAccessToken,
  setAccessTokenRefresher,
  refreshAccessToken,
  isAccessTokenExpiring,
} from '../api/token'
import { restoreRefreshSession } from '../api/session'
import { AuthContext } from './auth-context'

// Provides authentication state and functions to the application.
export function AuthProvider({ children }: { children: ReactNode }) {
  // Stores the authenticated user's profile and access token.
  const [user, setUser] = useState<User | null>(null)

  // Stores the access token used for authenticated API requests.
  const [token, setToken] = useState<string | null>(null)

  // Tracks when the current session expires due to inactivity.
  const [inactivityExpiresAt, setInactivityExpiresAt] = useState<string | null>(
    null,
  )

  // Tracks whether the initial session restoration is complete.
  const [isLoading, setIsLoading] = useState(true)

  // Indicates that session restoration failed because of a temporary error.
  const [restoreError, setRestoreError] = useState(false)

  // Tracks manual attempts to restore the user's session.
  const [restoreAttempt, setRestoreAttempt] = useState(0)

  // Tracks when the last activity update was sent to the backend.
  const lastActivitySentAt = useRef(0)

  // Prevents overlapping activity updates.
  const activityRequestInProgress = useRef(false)

  // Invalidates refresh requests started before logout or a new login.
  const authGeneration = useRef(0)

  // Restores the user's session using the stored refresh token.
  useEffect(() => {
    let cancelled = false

    async function restoreSession() {
      const generation = authGeneration.current
      const refreshToken = sessionStorage.getItem('refresh_token')

      if (!refreshToken) {
        setIsLoading(false)
        return
      }

      let tokenResponse

      try {
        // Renews the access token without extending the inactivity period.
        tokenResponse = await restoreRefreshSession(refreshToken)
      } catch (error) {
        if (cancelled || generation !== authGeneration.current) return

        // Clears the session only when the backend rejects its refresh token.
        if (
          error instanceof ApiError &&
          (error.status === 401 || error.status === 403)
        ) {
          sessionStorage.removeItem('refresh_token')
          sessionStorage.removeItem('expires_at')
          sessionStorage.removeItem('absolute_expires_at')
          setAccessToken(null)
          setToken(null)
          setUser(null)
          setInactivityExpiresAt(null)
        } else {
          // Preserves the session after temporary refresh failures.
          setRestoreError(true)
        }

        if (!cancelled) {
          setIsLoading(false)
        }

        return
      }

      if (cancelled || generation !== authGeneration.current) return

      // Stores the rotated refresh token and expiration timestamps.
      sessionStorage.setItem('refresh_token', tokenResponse.refresh_token)
      sessionStorage.setItem('expires_at', tokenResponse.expires_at)
      sessionStorage.setItem(
        'absolute_expires_at',
        tokenResponse.absolute_expires_at,
      )

      // Updates the inactivity expiration timestamp in React state.
      setInactivityExpiresAt(tokenResponse.expires_at)

      // Keeps the access token in memory only.
      setAccessToken(tokenResponse.access_token)
      setToken(tokenResponse.access_token)

      try {
        // Retrieves the authenticated user's profile.
        const currentUser = await getCurrentUser(tokenResponse.access_token)

        if (!cancelled && generation === authGeneration.current) {
          setUser(currentUser)
        }
      } catch {
        // Preserves the refreshed session if profile retrieval fails.
        if (!cancelled && generation === authGeneration.current) {
          setRestoreError(true)
        }
      } finally {
        if (!cancelled && generation === authGeneration.current) {
          setIsLoading(false)
        }
      }
    }

    restoreSession()

    return () => {
      cancelled = true
    }
  }, [restoreAttempt])

  // Registers the callback used to renew expired access tokens.
  useEffect(() => {
    setAccessTokenRefresher(async () => {
      const generation = authGeneration.current
      const refreshToken = sessionStorage.getItem('refresh_token')

      if (!refreshToken) {
        return null
      }

      try {
        // Renews the access token and rotates the refresh token.
        const tokenResponse = await restoreRefreshSession(refreshToken)

        // Ignores refresh results from an outdated authentication session.
        if (generation !== authGeneration.current) {
          return null
        }

        // Stores the rotated refresh token and expiration timestamps.
        sessionStorage.setItem('refresh_token', tokenResponse.refresh_token)
        sessionStorage.setItem('expires_at', tokenResponse.expires_at)
        sessionStorage.setItem(
          'absolute_expires_at',
          tokenResponse.absolute_expires_at,
        )

        // Updates the access token in memory.
        setAccessToken(tokenResponse.access_token)
        setToken(tokenResponse.access_token)

        return tokenResponse.access_token
      } catch (error) {
        if (generation !== authGeneration.current) {
          return null
        }

        // Clears the session if the backend rejects the refresh token.
        if (
          error instanceof ApiError &&
          (error.status === 401 || error.status === 403)
        ) {
          sessionStorage.removeItem('refresh_token')
          sessionStorage.removeItem('expires_at')
          sessionStorage.removeItem('absolute_expires_at')
          setAccessToken(null)
          setToken(null)
          setUser(null)

          // Clears the inactivity expiration timestamp.
          setInactivityExpiresAt(null)
        }

        throw error
      }
    })

    // Removes the callback when the authentication provider unmounts.
    return () => setAccessTokenRefresher(null)
  }, [])

  // Refreshes the session when the user returns to the application.
  useEffect(() => {
    async function handleVisibilityChange() {
      if (document.visibilityState !== 'visible') return

      const currentToken = token

      // Refresh only if the access token is expired or close to expiring.
      if (!currentToken || !isAccessTokenExpiring(currentToken)) return

      try {
        await refreshAccessToken()
      } catch {
        // Preserves the session after temporary failures.
      }
    }

    document.addEventListener('visibilitychange', handleVisibilityChange)

    return () => {
      document.removeEventListener('visibilitychange', handleVisibilityChange)
    }
  }, [token])

  // Renews the access token shortly before it expires.
  useEffect(() => {
    if (!token) return

    let timeoutId: ReturnType<typeof setTimeout>

    // Schedules a refresh, retrying after temporary failures.
    function scheduleRefresh(delay: number) {
      timeoutId = setTimeout(async () => {
        try {
          await refreshAccessToken()
        } catch {
          // Retries after a temporary backend or network failure.
          scheduleRefresh(60_000)
        }
      }, delay)
    }

    // Refreshes one minute before the 15-minute access token expires.
    scheduleRefresh(14 * 60 * 1000)

    // Clears the timer when the token changes or the provider unmounts.
    return () => clearTimeout(timeoutId)
  }, [token])

  // Tracks genuine user interactions and periodically reports activity.
  useEffect(() => {
    if (!user || !token) return

    // Captures the authenticated access token for the activity handler.
    const accessToken = token

    let active = true

    // Reports activity no more than once per minute.
    async function handleUserActivity() {
      const now = Date.now()

      if (
        activityRequestInProgress.current ||
        now - lastActivitySentAt.current < 60_000
      ) {
        return
      }

      const refreshToken = sessionStorage.getItem('refresh_token')

      if (!refreshToken) return

      // Records the request time to throttle repeated interactions.
      lastActivitySentAt.current = now
      activityRequestInProgress.current = true

      try {
        // Reports genuine activity without relying on background requests.
        const activity = await recordActivity(accessToken, refreshToken)

        if (active) {
          // Stores the updated inactivity and absolute expiration times.
          sessionStorage.setItem('expires_at', activity.expires_at)
          sessionStorage.setItem(
            'absolute_expires_at',
            activity.absolute_expires_at,
          )

          // Updates the inactivity expiration timestamp in React state.
          setInactivityExpiresAt(activity.expires_at)
        }
      } catch {
        // Leaves the existing session expiration unchanged on failure.
      } finally {
        activityRequestInProgress.current = false
      }
    }

    // Listens for meaningful mouse, touch, and keyboard interactions.
    window.addEventListener('pointerdown', handleUserActivity)
    window.addEventListener('keydown', handleUserActivity)

    // Removes event listeners when authentication state changes.
    return () => {
      active = false
      window.removeEventListener('pointerdown', handleUserActivity)
      window.removeEventListener('keydown', handleUserActivity)
    }
  }, [user, token])

  // Retries session restoration after a temporary failure.
  function retrySessionRestore() {
    setRestoreError(false)
    setIsLoading(true)
    setRestoreAttempt((attempt) => attempt + 1)
  }

  // Authenticates the user and stores the refresh session.
  async function login(username: string, password: string) {
    const tokenResponse = await loginUser(username, password)
    const accessToken = tokenResponse.access_token
    const currentUser = await getCurrentUser(accessToken)

    // Starts a new authentication generation.
    authGeneration.current += 1

    sessionStorage.setItem('refresh_token', tokenResponse.refresh_token)
    sessionStorage.setItem('expires_at', tokenResponse.expires_at)
    sessionStorage.setItem(
      'absolute_expires_at',
      tokenResponse.absolute_expires_at,
    )

    // Initializes the inactivity expiration timestamp for the new session.
    setInactivityExpiresAt(tokenResponse.expires_at)

    setAccessToken(accessToken)
    setToken(accessToken)
    setUser(currentUser)
  }

  // Registers a new user through the backend.
  async function register(username: string, email: string, password: string) {
    await registerUser(username, email, password)
  }

  // Deletes the account and clears the session after successful deletion.
  async function deleteAccount(password: string) {
    if (!token) {
      throw new Error('No authenticated session found.')
    }

    await deleteAccountRequest(token, password)
    logout()
  }

  // Changes the password and clears the session after successful password change.
  async function changePassword(currentPassword: string, newPassword: string) {
    if (!token) {
      throw new Error('No authenticated session found.')
    }

    await changePasswordRequest(token, currentPassword, newPassword)
    logout()
  }

  // Changes the email and refreshes the authenticated user's profile.
  async function changeEmail(email: string, currentPassword: string) {
    if (!token) {
      throw new Error('No authenticated session found.')
    }

    await changeEmailRequest(token, email, currentPassword)

    const currentUser = await getCurrentUser(token)
    setUser(currentUser)
  }

  // Changes the username and refreshes the authenticated user's profile.
  async function changeUsername(username: string, currentPassword: string) {
    if (!token) {
      throw new Error('No authenticated session found.')
    }

    await changeUsernameRequest(token, username, currentPassword)

    const currentUser = await getCurrentUser(token)
    setUser(currentUser)
  }

  // Revokes the current session and clears local authentication state.
  function logout() {
    // Invalidates any refresh requests that are still in progress.
    authGeneration.current += 1

    const refreshToken = sessionStorage.getItem('refresh_token')

    if (refreshToken) {
      logoutUser(refreshToken).catch(() => {
        // Local logout still proceeds if the backend is unavailable.
      })
    }

    sessionStorage.removeItem('refresh_token')
    sessionStorage.removeItem('expires_at')
    sessionStorage.removeItem('absolute_expires_at')

    setAccessToken(null)
    setToken(null)
    setUser(null)

    // Clears the inactivity expiration timestamp.
    setInactivityExpiresAt(null)
  }

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        inactivityExpiresAt,
        isLoading,
        restoreError,
        retrySessionRestore,
        login,
        register,
        changePassword,
        changeEmail,
        changeUsername,
        deleteAccount,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}
