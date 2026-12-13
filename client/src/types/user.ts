// Represents the authenticated user's public profile.
export interface User {
  id: number
  username: string
  email: string
}

// Represents the user information visible on a public music profile.
export interface PublicProfile {
  username: string
}

// Represents the tokens and expiration times returned after authentication.
export interface TokenResponse {
  access_token: string
  refresh_token: string
  expires_at: string
  absolute_expires_at: string
  token_type: string
}

// Represents the updated expiration times after genuine user activity.
export interface ActivityResponse {
  expires_at: string
  absolute_expires_at: string
}
