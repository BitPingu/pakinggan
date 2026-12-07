import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthProvider } from '../../src/context/AuthContext'
import { AuthContext } from '../../src/context/auth-context'
import {
  getCurrentUser,
  loginUser,
  logoutUser,
  recordActivity,
  refreshSession,
} from '../../src/api/auth'
import {
  getAccessToken,
  setAccessToken,
  withSessionOperation,
} from '../../src/api/token'
import type { User, TokenResponse } from '../../src/types/user'
import { ApiError } from '../../src/api/request'

// Mocks authentication API requests.
vi.mock('../../src/api/auth', () => ({
  changeEmail: vi.fn(),
  changePassword: vi.fn(),
  changeUsername: vi.fn(),
  deleteAccount: vi.fn(),
  getCurrentUser: vi.fn(),
  loginUser: vi.fn(),
  logoutUser: vi.fn(),
  recordActivity: vi.fn(),
  refreshSession: vi.fn(),
  registerUser: vi.fn(),
}))

// Mocks the shared access-token management functions.
vi.mock('../../src/api/token', () => {
  let sessionOperation: Promise<void> = Promise.resolve()

  return {
    setAccessToken: vi.fn(),
    setAccessTokenRefresher: vi.fn(),
    refreshAccessToken: vi.fn(),
    isAccessTokenExpiring: vi.fn(),
    getAccessToken: vi.fn(),
    withSessionOperation: vi.fn(<T,>(operation: () => Promise<T>) => {
      const result = sessionOperation.then(operation, operation)

      sessionOperation = result.then(
        () => undefined,
        () => undefined,
      )

      return result
    }),
  }
})

// Tests authentication state and session restoration behavior.
describe('AuthProvider', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    sessionStorage.clear()
  })

  // Provides a simple component for reading the authentication context.
  function TestConsumer() {
    return (
      <AuthContext.Consumer>
        {(context) => (
          <div>
            <span data-testid="user">
              {context?.user?.username ?? 'logged-out'}
            </span>
            <span data-testid="loading">{String(context?.isLoading)}</span>
            <span data-testid="restore-error">
              {String(context?.restoreError)}
            </span>
            <button onClick={() => context?.logout()}>Logout</button>
            <button onClick={() => context?.retrySessionRestore()}>
              Retry
            </button>
            <button onClick={() => context?.login('newuser', 'password')}>
              Login
            </button>
          </div>
        )}
      </AuthContext.Consumer>
    )
  }

  // Renders the provider with the test consumer.
  function renderAuthProvider() {
    return render(
      <AuthProvider>
        <TestConsumer />
      </AuthProvider>,
    )
  }

  // Ensures the provider renders its children.
  it('renders its children', async () => {
    renderAuthProvider()

    // Waits for initial session restoration to finish.
    await waitFor(() => {
      expect(screen.getByTestId('loading').textContent).toBe('false')
    })

    // Confirms no user is authenticated.
    expect(screen.getByTestId('user').textContent).toBe('logged-out')
  })

  // Restores an existing session using its stored refresh token.
  it('restores an existing session', async () => {
    // Defines the refreshed tokens and expiration timestamps.
    const tokenResponse: TokenResponse = {
      access_token: 'new-access-token',
      refresh_token: 'new-refresh-token',
      expires_at: '2026-12-07T15:00:00Z',
      absolute_expires_at: '2027-03-07T15:00:00Z',
      token_type: 'bearer',
    }

    // Defines the authenticated user's profile.
    const user: User = {
      id: 1,
      username: 'testuser',
      email: 'test@example.com',
    }

    // Stores the existing refresh token before rendering the provider.
    sessionStorage.setItem('refresh_token', 'old-refresh-token')

    // Mocks successful token refresh and profile retrieval.
    vi.mocked(refreshSession).mockResolvedValue(tokenResponse)
    vi.mocked(getCurrentUser).mockResolvedValue(user)

    renderAuthProvider()

    // Waits for the authenticated user to be restored.
    await waitFor(() => {
      expect(screen.getByTestId('user').textContent).toBe('testuser')
      expect(screen.getByTestId('loading').textContent).toBe('false')
    })

    // Confirms the existing refresh token was used.
    expect(refreshSession).toHaveBeenCalledWith('old-refresh-token')

    // Confirms the profile was retrieved using the new access token.
    expect(getCurrentUser).toHaveBeenCalledWith('new-access-token')

    // Confirms the new access token was stored in memory.
    expect(setAccessToken).toHaveBeenCalledWith('new-access-token')

    // Confirms the rotated refresh token was stored.
    expect(sessionStorage.getItem('refresh_token')).toBe('new-refresh-token')
  })

  // Preserves the refreshed session when profile retrieval fails.
  it('preserves the refreshed session after profile retrieval fails', async () => {
    // Defines the refreshed tokens and expiration timestamps.
    const tokenResponse: TokenResponse = {
      access_token: 'new-access-token',
      refresh_token: 'new-refresh-token',
      expires_at: '2026-12-07T15:00:00Z',
      absolute_expires_at: '2027-03-07T15:00:00Z',
      token_type: 'bearer',
    }

    // Stores an existing refresh token before rendering the provider.
    sessionStorage.setItem('refresh_token', 'old-refresh-token')

    // Mocks successful token refresh followed by failed profile retrieval.
    vi.mocked(refreshSession).mockResolvedValue(tokenResponse)
    vi.mocked(getCurrentUser).mockRejectedValue(
      new Error('Profile request failed'),
    )

    renderAuthProvider()

    // Waits for session restoration and profile retrieval to finish.
    await waitFor(() => {
      expect(screen.getByTestId('loading').textContent).toBe('false')
      expect(screen.getByTestId('restore-error').textContent).toBe('true')
    })

    // Confirms the user remains unauthenticated.
    expect(screen.getByTestId('user').textContent).toBe('logged-out')

    // Confirms the refreshed session information was preserved.
    expect(sessionStorage.getItem('refresh_token')).toBe('new-refresh-token')
    expect(sessionStorage.getItem('expires_at')).toBe(tokenResponse.expires_at)
    expect(sessionStorage.getItem('absolute_expires_at')).toBe(
      tokenResponse.absolute_expires_at,
    )

    // Confirms the refreshed access token was stored in memory.
    expect(setAccessToken).toHaveBeenCalledWith('new-access-token')
  })

  // Preserves the stored session when a temporary refresh failure occurs.
  it('preserves the session after a temporary refresh failure', async () => {
    // Stores an existing refresh token before rendering the provider.
    sessionStorage.setItem('refresh_token', 'existing-refresh-token')

    // Simulates a temporary network failure during session restoration.
    vi.mocked(refreshSession).mockRejectedValue(new Error('Network error'))

    renderAuthProvider()

    // Waits for session restoration to finish.
    await waitFor(() => {
      expect(screen.getByTestId('loading').textContent).toBe('false')
    })

    // Confirms the user remains unauthenticated.
    expect(screen.getByTestId('user').textContent).toBe('logged-out')

    // Confirms the existing refresh token was preserved.
    expect(sessionStorage.getItem('refresh_token')).toBe(
      'existing-refresh-token',
    )

    // Confirms the provider attempted to restore the session.
    expect(refreshSession).toHaveBeenCalledWith('existing-refresh-token')
  })

  // Clears the stored session when the refresh token is rejected.
  it('clears the session after an unauthorized refresh failure', async () => {
    // Stores an invalid refresh token and expiration timestamps.
    sessionStorage.setItem('refresh_token', 'invalid-refresh-token')
    sessionStorage.setItem('expires_at', '2026-12-07T15:00:00Z')
    sessionStorage.setItem('absolute_expires_at', '2027-03-07T15:00:00Z')

    // Simulates the backend rejecting the refresh token with HTTP 401.
    vi.mocked(refreshSession).mockRejectedValue(
      new ApiError('Invalid refresh token', 401),
    )

    renderAuthProvider()

    // Waits for session restoration to finish.
    await waitFor(() => {
      expect(screen.getByTestId('loading').textContent).toBe('false')
    })

    // Confirms the user remains unauthenticated.
    expect(screen.getByTestId('user').textContent).toBe('logged-out')

    // Confirms all stored session information was removed.
    expect(sessionStorage.getItem('refresh_token')).toBeNull()
    expect(sessionStorage.getItem('expires_at')).toBeNull()
    expect(sessionStorage.getItem('absolute_expires_at')).toBeNull()

    // Confirms the rejected refresh request was attempted.
    expect(refreshSession).toHaveBeenCalledWith('invalid-refresh-token')

    // Confirms the in-memory access token was cleared.
    expect(setAccessToken).toHaveBeenCalledWith(null)
  })

  // Restores the session after retrying a temporary refresh failure.
  it('restores the session after a successful retry', async () => {
    // Defines the refreshed tokens and expiration timestamps.
    const tokenResponse: TokenResponse = {
      access_token: 'new-access-token',
      refresh_token: 'new-refresh-token',
      expires_at: '2026-12-07T15:00:00Z',
      absolute_expires_at: '2027-03-07T15:00:00Z',
      token_type: 'bearer',
    }

    // Defines the authenticated user's profile.
    const user: User = {
      id: 1,
      username: 'testuser',
      email: 'test@example.com',
    }

    // Stores an existing refresh token before rendering the provider.
    sessionStorage.setItem('refresh_token', 'existing-refresh-token')

    // Simulates an initial network failure followed by a successful refresh.
    vi.mocked(refreshSession)
      .mockRejectedValueOnce(new Error('Network error'))
      .mockResolvedValueOnce(tokenResponse)

    // Mocks successful profile retrieval after the retry.
    vi.mocked(getCurrentUser).mockResolvedValue(user)

    renderAuthProvider()

    // Waits for the initial restoration attempt to finish.
    await waitFor(() => {
      expect(screen.getByTestId('loading').textContent).toBe('false')
    })

    // Confirms the existing refresh token was preserved.
    expect(sessionStorage.getItem('refresh_token')).toBe(
      'existing-refresh-token',
    )

    // Triggers another session restoration attempt.
    fireEvent.click(screen.getByText('Retry'))

    // Waits for the authenticated user to be restored.
    await waitFor(() => {
      expect(screen.getByTestId('user').textContent).toBe('testuser')
      expect(screen.getByTestId('loading').textContent).toBe('false')
    })

    // Confirms both refresh attempts used the existing refresh token.
    expect(refreshSession).toHaveBeenCalledTimes(2)
    expect(refreshSession).toHaveBeenNthCalledWith(1, 'existing-refresh-token')
    expect(refreshSession).toHaveBeenNthCalledWith(2, 'existing-refresh-token')

    // Confirms the rotated refresh token was stored.
    expect(sessionStorage.getItem('refresh_token')).toBe('new-refresh-token')
  })

  // Prevents a pending refresh response from restoring a logged-out session.
  it('does not restore the session after logout during a refresh', async () => {
    // Creates a pending refresh request that can be resolved after logout.
    let resolveRefresh!: (response: TokenResponse) => void

    const pendingRefresh = new Promise<TokenResponse>((resolve) => {
      resolveRefresh = resolve
    })

    // Mocks successful backend logout.
    vi.mocked(logoutUser).mockResolvedValue(undefined)

    // Stores an existing refresh token before rendering the provider.
    sessionStorage.setItem('refresh_token', 'existing-refresh-token')

    // Keeps the initial refresh request pending.
    vi.mocked(refreshSession).mockReturnValue(pendingRefresh)

    renderAuthProvider()

    // Waits until the initial refresh request has started.
    await waitFor(() => {
      expect(refreshSession).toHaveBeenCalledWith('existing-refresh-token')
    })

    // Logs out before the refresh request completes.
    fireEvent.click(screen.getByText('Logout'))

    // Confirms local session information was immediately cleared.
    expect(sessionStorage.getItem('refresh_token')).toBeNull()
    expect(screen.getByTestId('user').textContent).toBe('logged-out')

    // Resolves the refresh request after logout has already occurred.
    resolveRefresh({
      access_token: 'late-access-token',
      refresh_token: 'late-refresh-token',
      expires_at: '2026-12-07T15:00:00Z',
      absolute_expires_at: '2027-03-07T15:00:00Z',
      token_type: 'bearer',
    })

    // Waits for logout to revoke the rotated refresh token.
    await waitFor(() => {
      expect(logoutUser).toHaveBeenCalledWith('late-refresh-token')
    })

    // Confirms the original refresh token was not used for revocation.
    expect(logoutUser).not.toHaveBeenCalledWith('existing-refresh-token')

    // Confirms the late response did not recreate the session.
    expect(sessionStorage.getItem('refresh_token')).toBeNull()
    expect(sessionStorage.getItem('expires_at')).toBeNull()
    expect(sessionStorage.getItem('absolute_expires_at')).toBeNull()
    expect(setAccessToken).toHaveBeenCalledWith(null)
    expect(screen.getByTestId('user').textContent).toBe('logged-out')
  })

  // Prevents an old session restoration from overwriting a new login.
  it('preserves the new session when an old refresh request completes', async () => {
    // Creates a pending refresh request for the previous session.
    let resolveRefresh!: (response: TokenResponse) => void

    const pendingRefresh = new Promise<TokenResponse>((resolve) => {
      resolveRefresh = resolve
    })

    // Defines the new user's login response.
    const loginResponse: TokenResponse = {
      access_token: 'new-user-access-token',
      refresh_token: 'new-user-refresh-token',
      expires_at: '2026-12-07T15:00:00Z',
      absolute_expires_at: '2027-03-07T15:00:00Z',
      token_type: 'bearer',
    }

    // Defines the new user's profile.
    const newUser: User = {
      id: 2,
      username: 'newuser',
      email: 'newuser@example.com',
    }

    // Stores the previous user's refresh token.
    sessionStorage.setItem('refresh_token', 'old-user-refresh-token')

    // Keeps the previous session restoration pending.
    vi.mocked(refreshSession).mockReturnValue(pendingRefresh)

    // Mocks successful login and profile retrieval for the new user.
    vi.mocked(loginUser).mockResolvedValue(loginResponse)
    vi.mocked(getCurrentUser).mockResolvedValue(newUser)

    renderAuthProvider()

    // Waits until the previous session refresh has started.
    await waitFor(() => {
      expect(refreshSession).toHaveBeenCalledWith('old-user-refresh-token')
    })

    // Logs in as the new user before the old refresh completes.
    fireEvent.click(screen.getByText('Login'))

    // Waits for the new user's session to become active.
    await waitFor(() => {
      expect(screen.getByTestId('user').textContent).toBe('newuser')
    })

    // Confirms the new user's refresh token was stored.
    expect(sessionStorage.getItem('refresh_token')).toBe(
      'new-user-refresh-token',
    )

    // Resolves the previous user's refresh request.
    resolveRefresh({
      access_token: 'old-user-access-token',
      refresh_token: 'old-user-new-refresh-token',
      expires_at: '2026-12-07T15:00:00Z',
      absolute_expires_at: '2027-03-07T15:00:00Z',
      token_type: 'bearer',
    })

    // Confirms the old response cannot overwrite the new session.
    await waitFor(() => {
      expect(screen.getByTestId('user').textContent).toBe('newuser')
    })

    expect(sessionStorage.getItem('refresh_token')).toBe(
      'new-user-refresh-token',
    )
    expect(setAccessToken).toHaveBeenCalledWith('new-user-access-token')
  })

  // Waits for an in-progress refresh before recording user activity.
  it('waits for refresh rotation before recording activity', async () => {
    // Defines the initial session tokens and expiration timestamps.
    const initialTokenResponse: TokenResponse = {
      access_token: 'initial-access-token',
      refresh_token: 'initial-refresh-token',
      expires_at: '2026-12-07T15:00:00Z',
      absolute_expires_at: '2027-03-07T15:00:00Z',
      token_type: 'bearer',
    }

    // Defines the authenticated user's profile.
    const user: User = {
      id: 1,
      username: 'testuser',
      email: 'test@example.com',
    }

    // Defines the updated activity expiration timestamps.
    const activityResponse = {
      expires_at: '2026-12-07T16:00:00Z',
      absolute_expires_at: '2027-03-07T15:00:00Z',
    }

    // Creates a pending refresh operation that can be resolved later.
    let resolveRefresh!: () => void

    const pendingRefresh = new Promise<void>((resolve) => {
      resolveRefresh = resolve
    })

    // Stores an existing refresh token before rendering the provider.
    sessionStorage.setItem('refresh_token', 'old-refresh-token')

    // Mocks successful session restoration and activity recording.
    vi.mocked(refreshSession).mockResolvedValue(initialTokenResponse)
    vi.mocked(getCurrentUser).mockResolvedValue(user)
    vi.mocked(getAccessToken).mockReturnValue('initial-access-token')
    vi.mocked(recordActivity).mockResolvedValue(activityResponse)

    renderAuthProvider()

    // Waits for the authenticated session to be restored.
    await waitFor(() => {
      expect(screen.getByTestId('user').textContent).toBe('testuser')
    })

    // Starts a refresh operation and keeps it pending.
    const refreshOperation = withSessionOperation(async () => {
      await pendingRefresh

      // Stores the rotated tokens after the refresh completes.
      sessionStorage.setItem('refresh_token', 'rotated-refresh-token')
      vi.mocked(getAccessToken).mockReturnValue('rotated-access-token')
    })

    // Simulates user activity while the refresh is still in progress.
    fireEvent.pointerDown(window)

    // Confirms activity recording waits for the refresh operation.
    expect(recordActivity).not.toHaveBeenCalled()

    // Allows the refresh operation to finish.
    resolveRefresh()
    await refreshOperation

    // Waits for activity recording to use the rotated session tokens.
    await waitFor(() => {
      expect(recordActivity).toHaveBeenCalledWith(
        'rotated-access-token',
        'rotated-refresh-token',
      )
    })

    // Confirms the updated expiration timestamps were stored.
    expect(sessionStorage.getItem('expires_at')).toBe(
      activityResponse.expires_at,
    )
    expect(sessionStorage.getItem('absolute_expires_at')).toBe(
      activityResponse.absolute_expires_at,
    )
  })
})
