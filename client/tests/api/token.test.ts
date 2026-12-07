import { beforeEach, describe, expect, it, vi } from 'vitest'

import {
  getAccessToken,
  isAccessTokenExpiring,
  refreshAccessToken,
  setAccessToken,
  setAccessTokenRefresher,
} from '../../src/api/token'

// Creates a JWT-like token with the supplied expiration timestamp.
function createToken(exp: number): string {
  const payload = btoa(JSON.stringify({ exp })).replace(/=/g, '')
  return `header.${payload}.signature`
}

// Tests storing, retrieving, and refreshing the in-memory access token.
describe('access token management', () => {
  beforeEach(() => {
    setAccessToken(null)
    setAccessTokenRefresher(null)
  })

  it('returns null when no access token is stored', () => {
    expect(getAccessToken()).toBeNull()
  })

  it('stores and returns an access token', () => {
    setAccessToken('test-access-token')

    expect(getAccessToken()).toBe('test-access-token')
  })

  it('clears the access token', () => {
    setAccessToken('test-access-token')
    setAccessToken(null)

    expect(getAccessToken()).toBeNull()
  })

  it('returns null when no refresh callback is registered', async () => {
    await expect(refreshAccessToken()).resolves.toBeNull()
  })

  it('uses the registered callback to refresh the access token', async () => {
    const refresher = vi.fn().mockResolvedValue('new-access-token')

    setAccessTokenRefresher(refresher)

    await expect(refreshAccessToken()).resolves.toBe('new-access-token')
    expect(refresher).toHaveBeenCalledOnce()
  })

  // Ensures concurrent callers share one refresh request.
  it('shares one refresh request between concurrent callers', async () => {
    let resolveRefresh!: (token: string) => void

    const refresher = vi.fn(
      () =>
        new Promise<string>((resolve) => {
          resolveRefresh = resolve
        }),
    )

    setAccessTokenRefresher(refresher)

    const firstRequest = refreshAccessToken()
    const secondRequest = refreshAccessToken()

    expect(refresher).toHaveBeenCalledOnce()

    resolveRefresh('new-access-token')

    await expect(firstRequest).resolves.toBe('new-access-token')
    await expect(secondRequest).resolves.toBe('new-access-token')
  })
})

// Tests access token expiration detection.
describe('isAccessTokenExpiring', () => {
  it('returns false when the token is not close to expiration', () => {
    const token = createToken(Date.now() / 1000 + 120)

    expect(isAccessTokenExpiring(token)).toBe(false)
  })

  it('returns true when the token is close to expiration', () => {
    const token = createToken(Date.now() / 1000 + 30)

    expect(isAccessTokenExpiring(token)).toBe(true)
  })

  it('returns true when the token has expired', () => {
    const token = createToken(Date.now() / 1000 - 60)

    expect(isAccessTokenExpiring(token)).toBe(true)
  })

  it('respects a custom expiration buffer', () => {
    const token = createToken(Date.now() / 1000 + 120)

    expect(isAccessTokenExpiring(token, 180)).toBe(true)
    expect(isAccessTokenExpiring(token, 60)).toBe(false)
  })

  it('returns true when the token has no expiration claim', () => {
    const payload = btoa(JSON.stringify({ sub: '123' }))
    const token = `header.${payload}.signature`

    expect(isAccessTokenExpiring(token)).toBe(true)
  })

  it('returns true when the token is malformed', () => {
    expect(isAccessTokenExpiring('invalid-token')).toBe(true)
    expect(isAccessTokenExpiring('header.invalid-payload.signature')).toBe(true)
  })
})
