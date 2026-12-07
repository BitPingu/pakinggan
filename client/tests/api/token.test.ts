import { beforeEach, describe, expect, it, vi } from 'vitest'

import {
  getAccessToken,
  isAccessTokenExpiring,
  refreshAccessToken,
  setAccessToken,
  setAccessTokenRefresher,
  withSessionOperation,
} from '../../src/api/token'

// Creates a JWT-like token with the supplied expiration timestamp.
function createToken(exp: number): string {
  const payload = btoa(JSON.stringify({ exp })).replace(/=/g, '')
  return `header.${payload}.signature`
}

// Tests access token storage and refresh operations.
describe('access token management', () => {
  beforeEach(() => {
    setAccessToken(null)
    setAccessTokenRefresher(null)
  })

  // Verifies that no access token is returned when none is stored.
  it('returns null when no access token is stored', () => {
    expect(getAccessToken()).toBeNull()
  })

  // Verifies that an access token can be stored and retrieved.
  it('stores and returns an access token', () => {
    setAccessToken('test-access-token')

    expect(getAccessToken()).toBe('test-access-token')
  })

  // Verifies that the stored access token can be cleared.
  it('clears the access token', () => {
    setAccessToken('test-access-token')
    setAccessToken(null)

    expect(getAccessToken()).toBeNull()
  })

  // Verifies that no refresh occurs without a registered callback.
  it('returns null when no refresh callback is registered', async () => {
    await expect(refreshAccessToken()).resolves.toBeNull()
  })

  // Verifies that the registered callback refreshes the access token.
  it('uses the registered callback to refresh the access token', async () => {
    const refresher = vi.fn().mockResolvedValue('new-access-token')

    setAccessTokenRefresher(refresher)

    await expect(refreshAccessToken()).resolves.toBe('new-access-token')
    expect(refresher).toHaveBeenCalledOnce()
  })

  // Verifies that concurrent callers share one refresh request.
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

    // Waits until the queued refresh operation starts.
    await vi.waitFor(() => {
      expect(refresher).toHaveBeenCalledOnce()
    })

    resolveRefresh('new-access-token')

    await expect(firstRequest).resolves.toBe('new-access-token')
    await expect(secondRequest).resolves.toBe('new-access-token')
  })

  // Verifies that session operations execute sequentially.
  it('waits for the previous session operation to finish', async () => {
    let finishFirst!: () => void
    const order: string[] = []

    const firstOperation = withSessionOperation(async () => {
      order.push('first-start')

      await new Promise<void>((resolve) => {
        finishFirst = resolve
      })

      order.push('first-end')
    })

    const secondOperation = withSessionOperation(async () => {
      order.push('second')
    })

    // Waits until the first operation starts.
    await vi.waitFor(() => {
      expect(order).toEqual(['first-start'])
    })

    // Confirms the second operation is still waiting.
    expect(order).toEqual(['first-start'])

    finishFirst()

    await Promise.all([firstOperation, secondOperation])

    expect(order).toEqual(['first-start', 'first-end', 'second'])
  })
})

// Tests access token expiration detection.
describe('isAccessTokenExpiring', () => {
  // Verifies that tokens with sufficient lifetime are not expiring.
  it('returns false when the token is not close to expiration', () => {
    const token = createToken(Date.now() / 1000 + 120)

    expect(isAccessTokenExpiring(token)).toBe(false)
  })

  // Verifies that tokens within the expiration buffer are expiring.
  it('returns true when the token is close to expiration', () => {
    const token = createToken(Date.now() / 1000 + 30)

    expect(isAccessTokenExpiring(token)).toBe(true)
  })

  // Verifies that expired tokens are detected.
  it('returns true when the token has expired', () => {
    const token = createToken(Date.now() / 1000 - 60)

    expect(isAccessTokenExpiring(token)).toBe(true)
  })

  // Verifies that a custom expiration buffer is respected.
  it('respects a custom expiration buffer', () => {
    const token = createToken(Date.now() / 1000 + 120)

    expect(isAccessTokenExpiring(token, 180)).toBe(true)
    expect(isAccessTokenExpiring(token, 60)).toBe(false)
  })

  // Verifies that tokens without an expiration claim are treated as expiring.
  it('returns true when the token has no expiration claim', () => {
    const payload = btoa(JSON.stringify({ sub: '123' }))
    const token = `header.${payload}.signature`

    expect(isAccessTokenExpiring(token)).toBe(true)
  })

  // Verifies that malformed tokens are treated as expiring.
  it('returns true when the token is malformed', () => {
    expect(isAccessTokenExpiring('invalid-token')).toBe(true)
    expect(isAccessTokenExpiring('header.invalid-payload.signature')).toBe(true)
  })
})
