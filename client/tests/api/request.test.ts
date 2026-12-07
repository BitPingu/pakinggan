import { beforeEach, describe, expect, it, vi } from 'vitest'

import { apiRequest, ApiError } from '../../src/api/request'
import { setAccessToken, setAccessTokenRefresher } from '../../src/api/token'

vi.mock('../../src/api/client', () => ({
  default: 'https://api.example.com',
}))

// Creates a successful JSON response for mocked API requests.
function createResponse(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

// Tests API request authentication, token refresh, retries, and error handling.
describe('apiRequest', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
    setAccessTokenRefresher(null)
  })

  it('sends a public request without an authorization header', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(createResponse({ message: 'success' }))

    await expect(apiRequest('/public')).resolves.toEqual({
      message: 'success',
    })

    expect(fetchMock).toHaveBeenCalledOnce()

    const [, options] = fetchMock.mock.calls[0]
    expect(new Headers(options?.headers).has('Authorization')).toBe(false)
  })

  it('attaches the current access token to authenticated requests', async () => {
    setAccessToken('current-token')

    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(createResponse({ message: 'success' }))

    await apiRequest('/protected', { auth: true })

    const [, options] = fetchMock.mock.calls[0]

    expect(new Headers(options?.headers).get('Authorization')).toBe(
      'Bearer current-token',
    )
  })

  it('refreshes and retries an authenticated request after a 401', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(createResponse({ detail: 'Unauthorized' }, 401))
      .mockResolvedValueOnce(createResponse({ message: 'success' }))

    const refresher = vi.fn().mockResolvedValue('refreshed-token')
    setAccessTokenRefresher(refresher)

    await expect(apiRequest('/protected', { auth: true })).resolves.toEqual({
      message: 'success',
    })

    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(refresher).toHaveBeenCalledOnce()

    const [, retryOptions] = fetchMock.mock.calls[1]

    expect(new Headers(retryOptions?.headers).get('Authorization')).toBe(
      'Bearer refreshed-token',
    )
  })

  it('does not refresh a public request after a 401', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(createResponse({ detail: 'Unauthorized' }, 401))

    const refresher = vi.fn().mockResolvedValue('refreshed-token')
    setAccessTokenRefresher(refresher)

    await expect(apiRequest('/public')).rejects.toThrow(ApiError)

    expect(fetchMock).toHaveBeenCalledOnce()
    expect(refresher).not.toHaveBeenCalled()
  })

  it('does not retry when retryOnUnauthorized is false', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(createResponse({ detail: 'Unauthorized' }, 401))

    const refresher = vi.fn().mockResolvedValue('refreshed-token')
    setAccessTokenRefresher(refresher)

    await expect(
      apiRequest('/activity', {
        auth: true,
        retryOnUnauthorized: false,
      }),
    ).rejects.toThrow(ApiError)

    expect(fetchMock).toHaveBeenCalledOnce()
    expect(refresher).not.toHaveBeenCalled()
  })

  it('does not retry when refreshing returns null', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(createResponse({ detail: 'Unauthorized' }, 401))

    const refresher = vi.fn().mockResolvedValue(null)
    setAccessTokenRefresher(refresher)

    await expect(apiRequest('/protected', { auth: true })).rejects.toThrow(
      ApiError,
    )

    expect(fetchMock).toHaveBeenCalledOnce()
    expect(refresher).toHaveBeenCalledOnce()
  })

  it('does not retry more than once', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(createResponse({ detail: 'Unauthorized' }, 401))
      .mockResolvedValueOnce(createResponse({ detail: 'Unauthorized' }, 401))

    const refresher = vi.fn().mockResolvedValue('refreshed-token')
    setAccessTokenRefresher(refresher)

    await expect(apiRequest('/protected', { auth: true })).rejects.toThrow(
      ApiError,
    )

    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(refresher).toHaveBeenCalledOnce()
  })

  it('preserves the API error message and status', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      createResponse({ detail: 'Invalid session' }, 403),
    )

    await expect(apiRequest('/protected')).rejects.toMatchObject({
      name: 'ApiError',
      message: 'Invalid session',
      status: 403,
    })
  })

  it('returns undefined for a 204 response', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(null, { status: 204 }),
    )

    await expect(apiRequest('/protected')).resolves.toBeUndefined()
  })

  it('uses the explicitly supplied token instead of the stored token', async () => {
    setAccessToken('stored-token')

    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(createResponse({ message: 'success' }))

    await apiRequest('/protected', {
      token: 'explicit-token',
    })

    const [, options] = fetchMock.mock.calls[0]

    expect(new Headers(options?.headers).get('Authorization')).toBe(
      'Bearer explicit-token',
    )
  })
})
