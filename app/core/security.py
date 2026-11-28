"""Password hashing and JWT helpers.

Password hashing uses bcrypt, which is deliberately slow and salted per
hash. The plain password never leaves memory; only the hash is stored.

JWTs are signed with HS256 using JWT_SECRET from settings. The payload
contains the user id (`sub`) and an expiry (`exp`). Nothing secret ever
goes in the payload -- it is base64, not encrypted, and anyone can read it.
"""

from datetime import datetime, timedelta, timezone
from typing import Any

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

# bcrypt only. The default scheme is bcrypt, and `deprecated="auto"` would
# allow future migration to a stronger scheme without breaking old hashes.
_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class TokenError(Exception):
    """Raised when a token is missing, expired, or invalid."""


def hash_password(password: str) -> str:
    """Hash a plain password. Returns a bcrypt string safe to store."""
    return _pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    """Constant-time comparison of a plain password against a hash."""
    return _pwd_context.verify(plain, hashed)


def create_access_token(subject: str) -> str:
    """Create a signed JWT for `subject` (the user id) with an expiry."""
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.jwt_expire_minutes
    )
    payload: dict[str, Any] = {
        "sub": subject,
        "exp": expire,
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(
        payload,
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def decode_access_token(token: str) -> str:
    """Verify a JWT and return its `sub`.

    Raises TokenError if the token is missing, tampered, or expired.
    The caller turns this into a 401 response.
    """
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
    except JWTError as exc:
        raise TokenError("invalid or expired token") from exc

    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject:
        raise TokenError("token missing subject")
    return subject
