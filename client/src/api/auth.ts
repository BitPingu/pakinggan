import { apiRequest } from './request'
import type {
  ActivityResponse,
  PublicProfile,
  TokenResponse,
  User,
} from '../types/user'

interface PasswordResetResponse {
  message: string
}

// Registers a new user through the backend.
export async function registerUser(
  username: string,
  email: string,
  password: string,
): Promise<User> {
  return apiRequest<User>('/api/users/', {
    method: 'POST',
    body: JSON.stringify({ username, email, password }),
  })
}

// Authenticates a user and returns an access token.
export async function loginUser(
  username: string,
  password: string,
): Promise<TokenResponse> {
  return apiRequest<TokenResponse>('/api/users/login', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  })
}

// Renews the access token using the current refresh token.
export async function refreshSession(
  refreshToken: string,
): Promise<TokenResponse> {
  return apiRequest<TokenResponse>('/api/users/refresh', {
    method: 'POST',
    body: JSON.stringify({ refresh_token: refreshToken }),
  })
}

// Revokes the current refresh session when logging out.
export async function logoutUser(refreshToken: string): Promise<void> {
  return apiRequest<void>('/api/users/logout', {
    method: 'POST',
    body: JSON.stringify({ refresh_token: refreshToken }),
  })
}

// Extends the inactivity expiration after genuine user activity.
export async function recordActivity(
  accessToken: string,
  refreshToken: string,
): Promise<ActivityResponse> {
  return apiRequest<ActivityResponse>('/api/users/me/activity', {
    method: 'POST',
    body: JSON.stringify({ refresh_token: refreshToken }),
    token: accessToken,
    retryOnUnauthorized: false,
  })
}

// Retrieves the authenticated user's profile.
export async function getCurrentUser(token: string): Promise<User> {
  return apiRequest<User>('/api/users/me', { token })
}

// Retrieves a user's public music profile by username.
export async function getPublicProfile(
  username: string,
): Promise<PublicProfile> {
  return apiRequest<PublicProfile>(`/api/users/${encodeURIComponent(username)}`)
}

// Requests a password-reset email.
export async function forgotPassword(
  email: string,
): Promise<PasswordResetResponse> {
  return apiRequest<PasswordResetResponse>('/api/users/forgot-password', {
    method: 'POST',
    body: JSON.stringify({ email }),
  })
}

// Resets a user's password using a valid reset token.
export async function resetPassword(
  token: string,
  newPassword: string,
): Promise<PasswordResetResponse> {
  return apiRequest<PasswordResetResponse>('/api/users/reset-password', {
    method: 'POST',
    body: JSON.stringify({ token, new_password: newPassword }),
  })
}

// Changes the authenticated user's password after verifying their current password.
export async function changePassword(
  token: string,
  currentPassword: string,
  newPassword: string,
): Promise<PasswordResetResponse> {
  return apiRequest<PasswordResetResponse>('/api/users/me/password', {
    method: 'PUT',
    body: JSON.stringify({
      current_password: currentPassword,
      new_password: newPassword,
    }),
    token,
  })
}

// Changes the authenticated user's email after verifying their current password.
export async function changeEmail(
  token: string,
  email: string,
  currentPassword: string,
): Promise<PasswordResetResponse> {
  return apiRequest<PasswordResetResponse>('/api/users/me/email', {
    method: 'PUT',
    body: JSON.stringify({
      email,
      current_password: currentPassword,
    }),
    token,
  })
}

// Changes the authenticated user's username after verifying their current password.
export async function changeUsername(
  token: string,
  username: string,
  currentPassword: string,
): Promise<PasswordResetResponse> {
  return apiRequest<PasswordResetResponse>('/api/users/me/username', {
    method: 'PUT',
    body: JSON.stringify({
      username,
      current_password: currentPassword,
    }),
    token,
  })
}

// Deletes the authenticated user's account after password confirmation.
export async function deleteAccount(
  token: string,
  password: string,
): Promise<void> {
  return apiRequest<void>('/api/users/me', {
    method: 'DELETE',
    body: JSON.stringify({ password }),
    token,
  })
}
