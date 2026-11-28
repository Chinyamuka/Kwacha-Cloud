"""Authentication endpoints: register, login, me.

The handlers are deliberately short. The primitives (hashing, JWT,
current-user dependency) live elsewhere and are already tested; this
file composes them into the public API.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["auth"])

# The same message for "no such user" and "wrong password". Distinguishing
# them would let an attacker enumerate which emails are registered.
_INVALID_CREDENTIALS = "Invalid email or password"


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
) -> User:
    """Create a user. 409 if the email is already registered."""
    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        # The unique constraint on email is the real guard. A pre-check
        # by email would have a race condition between check and insert.
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        ) from None

    db.refresh(user)
    logger.info("registration: user_id=%s", user.id)
    return user


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Exchange email + password for a bearer token."""
    user = db.query(User).filter_by(email=payload.email).one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=_INVALID_CREDENTIALS,
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=_INVALID_CREDENTIALS,
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(str(user.id))
    logger.info("login: user_id=%s", user.id)
    return TokenResponse(access_token=token)


@router.get("/me", response_model=UserResponse)
def me(current: User = Depends(get_current_user)) -> User:
    """Return the authenticated user."""
    return current
