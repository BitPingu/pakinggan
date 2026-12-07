// Stores the access token in memory for authenticated API requests.
let accessToken: string | null = null

// Defines the callback used to renew an expired access token.
type AccessTokenRefresher = () => Promise<string | null>

// Stores the callback registered by the authentication provider.
let accessTokenRefresher: AccessTokenRefresher | null = null

// Shares an in-progress refresh request between concurrent callers.
let refreshPromise: Promise<string | null> | null = null

// Serializes operations that depend on the current access and refresh tokens.
let sessionOperation: Promise<void> = Promise.resolve()

// Runs a session operation after any previously queued operation completes.
export function withSessionOperation<T>(
  operation: () => Promise<T>,
): Promise<T> {
  const result = sessionOperation.then(operation, operation)

  // Keeps the queue running even when an operation fails.
  sessionOperation = result.then(
    () => undefined,
    () => undefined,
  )

  return result
}

// Returns the current access token.
export function getAccessToken(): string | null {
  return accessToken
}

// Updates the current access token.
export function setAccessToken(token: string | null): void {
  accessToken = token
}

// Registers or clears the access-token refresh callback.
export function setAccessTokenRefresher(
  refresher: AccessTokenRefresher | null,
): void {
  accessTokenRefresher = refresher
}

// Refreshes the access token, sharing an in-progress request when necessary.
export async function refreshAccessToken(): Promise<string | null> {
  if (!accessTokenRefresher) return null

  if (!refreshPromise) {
    refreshPromise = withSessionOperation(() =>
      accessTokenRefresher!(),
    ).finally(() => {
      refreshPromise = null
    })
  }

  return refreshPromise
}

// Checks whether an access token is expired or close to expiring.
export function isAccessTokenExpiring(
  token: string,
  bufferSeconds = 60,
): boolean {
  try {
    const payload = token.split('.')[1]

    if (!payload) return true

    const decodedPayload = JSON.parse(
      atob(payload.replace(/-/g, '+').replace(/_/g, '/')),
    )

    if (typeof decodedPayload.exp !== 'number') return true

    return decodedPayload.exp <= Date.now() / 1000 + bufferSeconds
  } catch {
    return true
  }
}
