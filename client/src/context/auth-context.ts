import { createContext } from 'react'
import type { User } from '../types/user'

// Defines the authentication data and functions shared across the application.
export interface AuthContextType {
  user: User | null // Currently authenticated user's profile.
  token: string | null // Access token used for authenticated API requests.
  inactivityExpiresAt: string | null // Timestamp when the current session expires from inactivity.
  isLoading: boolean // Indicates whether the initial session restoration is in progress.
  restoreError: boolean // Indicates whether session restoration failed because of a temporary error.
  retrySessionRestore: () => void // Retries restoring the user's session after a temporary failure.
  dismissRestoreError: () => void // Clears the session restoration error.
  login: (username: string, password: string) => Promise<void> // Authenticates the user.
  register: (username: string, email: string, password: string) => Promise<void> // Registers a new user.
  deleteAccount: (password: string) => Promise<void> // Deletes the account and clears the session.
  changePassword: (
    currentPassword: string,
    newPassword: string,
  ) => Promise<void> // Changes the password of the authenticated user.
  changeEmail: (email: string, currentPassword: string) => Promise<void>
  changeUsername: (username: string, currentPassword: string) => Promise<void>
  logout: () => void // Clears the current authentication session.
}

// Creates the authentication context.
export const AuthContext = createContext<AuthContextType | undefined>(undefined)
