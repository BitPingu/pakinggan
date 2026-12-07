import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { TokenResponse } from '../../src/types/user'

// Mocks the backend refresh request.
vi.mock('../../src/api/auth', () => ({
  refreshSession: vi.fn(),
}))

import { refreshSession } from '../../src/api/auth'
import { restoreRefreshSession } from '../../src/api/session'

const mockedRefreshSession = vi.mocked(refreshSession)

describe('session restoration', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  // Ensures concurrent callers using the same token share one request.
  it('shares a refresh request for the same refresh token', async () => {
    let resolveRefresh!: (response: TokenResponse) => void

    mockedRefreshSession.mockReturnValue(
      new Promise((resolve) => {
        resolveRefresh = resolve
      }),
    )

    const firstRequest = restoreRefreshSession('refresh-token-a')
    const secondRequest = restoreRefreshSession('refresh-token-a')

    expect(mockedRefreshSession).toHaveBeenCalledOnce()
    expect(mockedRefreshSession).toHaveBeenCalledWith('refresh-token-a')

    const response = {
      access_token: 'access-token',
      refresh_token: 'new-refresh-token',
      expires_at: '2026-12-07T12:00:00Z',
      absolute_expires_at: '2027-03-07T12:00:00Z',
      token_type: 'bearer',
    } as TokenResponse

    resolveRefresh(response)

    await expect(firstRequest).resolves.toEqual(response)
    await expect(secondRequest).resolves.toEqual(response)
  })

  // Ensures different refresh tokens do not share a request.
  it('creates separate requests for different refresh tokens', async () => {
    mockedRefreshSession.mockImplementation(async (refreshToken) => ({
      access_token: `access-${refreshToken}`,
      refresh_token: `new-${refreshToken}`,
      expires_at: '2026-12-07T12:00:00Z',
      absolute_expires_at: '2027-03-07T12:00:00Z',
      token_type: 'bearer',
    }))

    const firstRequest = restoreRefreshSession('refresh-token-a')
    const secondRequest = restoreRefreshSession('refresh-token-b')

    await expect(firstRequest).resolves.toMatchObject({
      access_token: 'access-refresh-token-a',
    })

    await expect(secondRequest).resolves.toMatchObject({
      access_token: 'access-refresh-token-b',
    })

    expect(mockedRefreshSession).toHaveBeenCalledTimes(2)
  })

  // Ensures a completed request is not reused by later calls.
  it('starts a new request after the previous request completes', async () => {
    mockedRefreshSession.mockResolvedValue({
      access_token: 'access-token',
      refresh_token: 'new-refresh-token',
      expires_at: '2026-12-07T12:00:00Z',
      absolute_expires_at: '2027-03-07T12:00:00Z',
      token_type: 'bearer',
    })

    await restoreRefreshSession('refresh-token-a')
    await restoreRefreshSession('refresh-token-a')

    expect(mockedRefreshSession).toHaveBeenCalledTimes(2)
  })
})
