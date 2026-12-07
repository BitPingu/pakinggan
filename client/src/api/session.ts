import { refreshSession } from './auth'

// Tracks in-progress refresh requests by their refresh token.
const sessionRestorePromises = new Map<
  string,
  ReturnType<typeof refreshSession>
>()

// Prevents simultaneous requests using the same refresh token.
export function restoreRefreshSession(refreshToken: string) {
  const existingPromise = sessionRestorePromises.get(refreshToken)

  if (existingPromise) {
    return existingPromise
  }

  const refreshPromise = refreshSession(refreshToken).finally(() => {
    // Removes only the promise associated with this refresh token.
    sessionRestorePromises.delete(refreshToken)
  })

  sessionRestorePromises.set(refreshToken, refreshPromise)

  return refreshPromise
}
