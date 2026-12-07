import { beforeEach, describe, expect, it, vi } from 'vitest'

import { apiRequest } from '../../src/api/request'
import { recordActivity } from '../../src/api/auth'

vi.mock('../../src/api/request', () => ({
  apiRequest: vi.fn(),
}))

const mockedApiRequest = vi.mocked(apiRequest)

describe('recordActivity', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  // Verifies that activity requests include the access and refresh tokens.
  it('sends the refresh token and uses the supplied access token', async () => {
    const response = {
      expires_at: '2026-12-14T12:00:00Z',
      absolute_expires_at: '2027-03-07T12:00:00Z',
    }

    mockedApiRequest.mockResolvedValue(response)

    await expect(
      recordActivity('access-token', 'refresh-token'),
    ).resolves.toEqual(response)

    expect(mockedApiRequest).toHaveBeenCalledOnce()
    expect(mockedApiRequest).toHaveBeenCalledWith('/api/users/me/activity', {
      method: 'POST',
      body: JSON.stringify({ refresh_token: 'refresh-token' }),
      token: 'access-token',
      retryOnUnauthorized: false,
    })
  })

  // Verifies that activity request failures are propagated to the caller.
  it('propagates API errors', async () => {
    const error = new Error('Session expired')

    mockedApiRequest.mockRejectedValue(error)

    await expect(
      recordActivity('access-token', 'refresh-token'),
    ).rejects.toThrow('Session expired')
  })
})
