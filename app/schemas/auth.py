"""Request and response schemas for authentication.

These models are the API contract. Input is validated here, at the
boundary; routes trust the validated result. Responses deliberately
exclude password hashes -- if a field is not in the model, it cannot leak.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

# Minimum password length. 8 is a defensible floor for this project;
# longer is better, but 8 is what the tests will assert against.
MIN_PASSWORD_LENGTH = 8


class RegisterRequest(BaseModel):
    """Payload for POST /api/v1/auth/register."""

    email: EmailStr
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=128)


class LoginRequest(BaseModel):
    """Payload for POST /api/v1/auth/login."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    """Response for POST /api/v1/auth/login."""

    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    """Public view of a user. Never includes the password hash."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    is_active: bool
    created_at: datetime
