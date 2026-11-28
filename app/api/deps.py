"""Reusable FastAPI dependencies.

`get_current_user` is the single place where a bearer token becomes a
`User`. Routes declare `user: User = Depends(get_current_user)` and either
get the authenticated user or a 401 -- they never parse tokens themselves.
"""

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import TokenError, decode_access_token
from app.models.user import User

# `auto_error=False` lets us raise a consistent 401 with our own detail
# message instead of FastAPI's default 403 for a missing header.
_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    """Return the authenticated user, or raise 401.

    Failure modes, all mapped to 401:
      - no Authorization header
      - header is not `Bearer <token>`
      - token is tampered or expired
      - token's subject is not a valid user id
      - user does not exist or is inactive
    """
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credentials is None or not credentials.credentials:
        raise unauthorized

    try:
        subject = decode_access_token(credentials.credentials)
    except TokenError:
        raise unauthorized from None

    try:
        user_id = int(subject)
    except ValueError:
        raise unauthorized from None

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise unauthorized

    return user
