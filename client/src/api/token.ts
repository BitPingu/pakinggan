// Stores the access token in memory for authenticated API requests.
let accessToken: string | null = null

// Defines the callback used to renew an expired access token.
type AccessTokenRefresher = () => Promise<string | null>

// Stores the callback registered by the authentication provider.
let accessTokenRefresher: AccessTokenRefresher | null = null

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

// Requests a new access token through the registered callback.
export async function refreshAccessToken(): Promise<string | null> {
  if (!accessTokenRefresher) {
    return null
  }

  return accessTokenRefresher()
}
