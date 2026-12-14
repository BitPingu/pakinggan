import { getAccessToken, refreshAccessToken } from './token'

import API_BASE_URL from './client'

// Represents an unsuccessful API response.
export class ApiError extends Error {
  public status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

// Defines the additional options supported by API requests.
interface ApiRequestOptions extends RequestInit {
  auth?: boolean
  token?: string
  retryOnUnauthorized?: boolean
}

// Sends a request and attaches the supplied access token when available.
async function sendRequest(
  path: string,
  options: RequestInit,
  accessToken: string | null,
): Promise<Response> {
  const headers = new Headers(options.headers)

  // Set the content type when sending a request body.
  if (options.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  // Attach the access token to authenticated requests.
  if (accessToken) {
    headers.set('Authorization', `Bearer ${accessToken}`)
  }

  return fetch(`${API_BASE_URL}${path}`, {
    ...options,
    credentials: options.credentials ?? 'include',
    headers,
  })
}

// Converts an unsuccessful response into an API error.
async function handleError(response: Response): Promise<never> {
  let message = `Request failed with status ${response.status}`

  try {
    // Extract the error message returned by the backend.
    const data = await response.json()

    if (typeof data.detail === 'string') {
      message = data.detail
    }
  } catch {
    // Use the default error message if the response isn't JSON.
  }

  throw new ApiError(message, response.status)
}

// Sends a request to the backend and handles its response.
export async function apiRequest<T>(
  path: string,
  options: ApiRequestOptions = {},
): Promise<T> {
  const {
    auth = false,
    token,
    retryOnUnauthorized = true,
    ...requestOptions
  } = options
  const requiresAuthentication = auth || Boolean(token)

  // Use the explicitly supplied token or the current in-memory token.
  const initialToken = requiresAuthentication
    ? (token ?? getAccessToken())
    : null

  // Send the initial request.
  let response = await sendRequest(path, requestOptions, initialToken)

  // Refresh the access token and retry once if authentication has expired.
  if (
    response.status === 401 &&
    requiresAuthentication &&
    retryOnUnauthorized
  ) {
    const refreshedToken = await refreshAccessToken()

    if (refreshedToken) {
      response = await sendRequest(path, requestOptions, refreshedToken)
    }
  }

  // Handle unsuccessful responses.
  if (!response.ok) {
    await handleError(response)
  }

  // Return undefined for successful requests without a response body.
  if (response.status === 204) {
    return undefined as T
  }

  // Return the parsed JSON response.
  return response.json()
}
