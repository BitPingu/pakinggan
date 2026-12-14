from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


# Validates incoming registration data, including the plaintext password.
class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=30)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    # Removes surrounding whitespace and ensures the username is not empty.
    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Username cannot be empty")

        return value


# Defines the user data returned by the API, excluding password information.
class UserResponse(BaseModel):
    id: int
    username: str
    email: EmailStr

    # Allows the schema to read data from SQLAlchemy model attributes.
    model_config = ConfigDict(from_attributes=True)


# Validates the username and password submitted during login.
class UserLogin(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)

    # Removes surrounding whitespace from the username.
    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        return value.strip()


# Validates the current password submitted when deleting an account.
class AccountDeletionRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)


# Validates the current and new passwords submitted when changing a password.
class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


# Validates the new email and current password submitted when changing an email.
class EmailChangeRequest(BaseModel):
    email: EmailStr
    current_password: str = Field(min_length=1, max_length=128)


# Validates the new username and current password submitted when changing a username.
class UsernameChangeRequest(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    current_password: str = Field(min_length=1, max_length=128)


# Defines the response returned after successful authentication.
class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    expires_at: datetime
    absolute_expires_at: datetime
    token_type: str = "bearer"


# Validates the refresh token submitted when renewing an access token.
class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=255)


# Identifies the refresh session associated with genuine user activity.
class ActivityRequest(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=255)


# Returns updated expiration times after genuine user activity.
class ActivityResponse(BaseModel):
    expires_at: datetime
    absolute_expires_at: datetime


# Validates the email submitted when requesting a password reset.
class ForgotPasswordRequest(BaseModel):
    email: EmailStr


# Validates the token and new password submitted during a password reset.
class PasswordResetRequest(BaseModel):
    token: str = Field(min_length=1, max_length=255)
    new_password: str = Field(min_length=8, max_length=128)


# Defines the generic response returned by password recovery endpoints.
class PasswordResetResponse(BaseModel):
    message: str


# Defines the listening history data displayed on a public profile.
class PublicRecentTrackResponse(BaseModel):
    title: str
    artist: str
    album: str | None = None
    album_image_url: str | None = None
    artist_image_url: str | None = None
    played_at: datetime


# Defines the public information returned when viewing a user's profile.
class PublicProfileResponse(BaseModel):
    username: str
    recent_tracks: list[PublicRecentTrackResponse] = Field(default_factory=list)
