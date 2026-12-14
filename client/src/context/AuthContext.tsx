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
  getAccessToken,
  setAccessToken,
  setAccessTokenRefresher,
  refreshAccessToken,
  isAccessTokenExpiring,
  withSessionOperation,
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

  // Identifies the authentication generation being logged out.
  const logoutGeneration = useRef<number | null>(null)

  // Stores a rotated refresh token that must be revoked during logout.
  const logoutRefreshToken = useRef<string | null>(null)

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
        // Waits for previous session operations before restoring the session.
        tokenResponse = await withSessionOperation(async () => {
          // Skips restoration if the authentication session has changed.
          if (generation !== authGeneration.current) return null

          // Reads the latest refresh token after previous operations finish.
          const currentRefreshToken = sessionStorage.getItem('refresh_token')

          if (!currentRefreshToken) return null

          // Renews the access token without extending the inactivity period.
          const tokenResponse = await restoreRefreshSession(currentRefreshToken)

          // Preserves the rotated token when an older restoration finishes during logout.
          if (generation !== authGeneration.current) {
            if (generation === logoutGeneration.current) {
              logoutRefreshToken.current = tokenResponse.refresh_token
            }

            return null
          }

          // Stores the rotated refresh token before another session operation can start.
          sessionStorage.setItem('refresh_token', tokenResponse.refresh_token)
          sessionStorage.setItem('expires_at', tokenResponse.expires_at)
          sessionStorage.setItem(
            'absolute_expires_at',
            tokenResponse.absolute_expires_at,
          )

          return tokenResponse
        })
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

      // Stops restoration if the refresh token is no longer available.
      if (!tokenResponse) {
        if (!cancelled) setIsLoading(false)
        return
      }

      if (cancelled || generation !== authGeneration.current) return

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
        const currentRefreshToken = sessionStorage.getItem('refresh_token')

        if (!currentRefreshToken) return null

        const tokenResponse = await restoreRefreshSession(currentRefreshToken)

        if (!tokenResponse) return null

        // Preserves the rotated token when an older refresh finishes during logout.
        if (generation !== authGeneration.current) {
          if (generation === logoutGeneration.current) {
            logoutRefreshToken.current = tokenResponse.refresh_token
          }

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

      // Records the request time to throttle repeated interactions.
      lastActivitySentAt.current = now
      activityRequestInProgress.current = true

      try {
        // Waits for any refresh operation before reading the current tokens.
        const result = await withSessionOperation(async () => {
          const currentAccessToken = getAccessToken()
          const currentRefreshToken = sessionStorage.getItem('refresh_token')

          if (!currentAccessToken || !currentRefreshToken) return null

          // Identifies the authenticated session making this request.
          const generation = authGeneration.current

          const activity = await recordActivity(
            currentAccessToken,
            currentRefreshToken,
          )

          return {
            activity,
            generation,
            refreshToken: currentRefreshToken,
          }
        })

        // Prevents an old activity response from updating a newer session.
        if (
          result &&
          active &&
          result.generation === authGeneration.current &&
          sessionStorage.getItem('refresh_token') === result.refreshToken
        ) {
          // Stores the updated inactivity and absolute expiration times.
          sessionStorage.setItem('expires_at', result.activity.expires_at)
          sessionStorage.setItem(
            'absolute_expires_at',
            result.activity.absolute_expires_at,
          )

          // Updates the inactivity expiration timestamp in React state.
          setInactivityExpiresAt(result.activity.expires_at)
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

  // Dismisses the session restoration error so the user can return to login.
  function dismissRestoreError() {
    setRestoreError(false)
  }

  // Authenticates the user and stores the refresh session.
  async function login(username: string, password: string) {
    // Starts a new authentication generation.
    authGeneration.current += 1

    const tokenResponse = await loginUser(username, password)
    const accessToken = tokenResponse.access_token
    const currentUser = await getCurrentUser(accessToken)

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
    // Identifies the session whose backend token must be revoked.
    const generationToLogout = authGeneration.current
    const refreshToken = sessionStorage.getItem('refresh_token')

    // Tracks the logout while an in-progress refresh may rotate its token.
    logoutGeneration.current = generationToLogout
    logoutRefreshToken.current = refreshToken

    // Invalidates any refresh requests started before logout.
    authGeneration.current += 1

    // Waits for existing session operations before revoking the latest token.
    void withSessionOperation(async () => {
      // Ignores this operation if a newer logout has replaced it.
      if (logoutGeneration.current !== generationToLogout) return

      const tokenToRevoke = logoutRefreshToken.current

      if (tokenToRevoke) {
        try {
          await logoutUser(tokenToRevoke)
        } catch {
          // Local logout still proceeds if the backend is unavailable.
        }
      }
    }).finally(() => {
      // Clears logout tracking only if it still belongs to this logout.
      if (logoutGeneration.current === generationToLogout) {
        logoutGeneration.current = null
        logoutRefreshToken.current = null
      }
    })

    // Clears local authentication immediately without waiting for the backend.
    sessionStorage.removeItem('refresh_token')
    sessionStorage.removeItem('expires_at')
    sessionStorage.removeItem('absolute_expires_at')

    setAccessToken(null)
    setToken(null)
    setUser(null)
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
        dismissRestoreError,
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
