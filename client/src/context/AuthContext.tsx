import { useEffect, useState, type ReactNode } from 'react'
import {
  deleteAccount as deleteAccountRequest,
  getCurrentUser,
  loginUser,
  registerUser,
  changePassword as changePasswordRequest,
  changeEmail as changeEmailRequest,
  changeUsername as changeUsernameRequest,
  refreshSession,
  logoutUser,
} from '../api/auth'
import type { User } from '../types/user'
import { ApiError } from '../api/request'
import { setAccessToken, setAccessTokenRefresher } from '../api/token'
import { AuthContext } from './auth-context'

// Shares an in-progress refresh request between component effect executions.
let sessionRestorePromise: ReturnType<typeof refreshSession> | null = null

// Prevents simultaneous requests from rotating the same refresh token.
function restoreRefreshSession(refreshToken: string) {
  if (!sessionRestorePromise) {
    sessionRestorePromise = refreshSession(refreshToken).finally(() => {
      sessionRestorePromise = null
    })
  }

  return sessionRestorePromise
}

// Provides authentication state and functions to the application.
export function AuthProvider({ children }: { children: ReactNode }) {
  // Stores the authenticated user's profile and access token.
  const [user, setUser] = useState<User | null>(null)
  const [token, setToken] = useState<string | null>(null)

  // Tracks whether the initial session restoration is complete.
  const [isLoading, setIsLoading] = useState(true)

  // Indicates that session restoration failed because of a temporary error.
  const [restoreError, setRestoreError] = useState(false)

  // Tracks manual attempts to restore the user's session.
  const [restoreAttempt, setRestoreAttempt] = useState(0)

  // Restores the user's session using the stored refresh token.
  useEffect(() => {
    let cancelled = false

    async function restoreSession() {
      const refreshToken = sessionStorage.getItem('refresh_token')

      if (!refreshToken) {
        setIsLoading(false)
        return
      }

      try {
        // Renews the access token without extending the inactivity period.
        const tokenResponse = await restoreRefreshSession(refreshToken)

        if (cancelled) return

        // Stores the rotated refresh token and expiration timestamps.
        sessionStorage.setItem('refresh_token', tokenResponse.refresh_token)
        sessionStorage.setItem('expires_at', tokenResponse.expires_at)
        sessionStorage.setItem(
          'absolute_expires_at',
          tokenResponse.absolute_expires_at,
        )

        // Keeps the access token in memory only.
        setAccessToken(tokenResponse.access_token)
        setToken(tokenResponse.access_token)

        // Retrieves the authenticated user's profile.
        const currentUser = await getCurrentUser(tokenResponse.access_token)

        if (!cancelled) {
          setUser(currentUser)
        }
      } catch (error) {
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
        } else {
          // Keeps the session available for retry after temporary failures.
          setRestoreError(true)
        }
      } finally {
        if (!cancelled) {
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
      const refreshToken = sessionStorage.getItem('refresh_token')

      if (!refreshToken) {
        return null
      }

      try {
        // Renews the access token and rotates the refresh token.
        const tokenResponse = await restoreRefreshSession(refreshToken)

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
        }

        throw error
      }
    })

    // Removes the callback when the authentication provider unmounts.
    return () => setAccessTokenRefresher(null)
  }, [])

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

    sessionStorage.setItem('refresh_token', tokenResponse.refresh_token)
    sessionStorage.setItem('expires_at', tokenResponse.expires_at)
    sessionStorage.setItem(
      'absolute_expires_at',
      tokenResponse.absolute_expires_at,
    )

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
  }

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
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
