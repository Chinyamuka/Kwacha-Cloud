"""Tests for the authentication endpoints.

These are integration tests: they use the real app and the real database
(the dev database in Docker). Each test creates a user with a unique
email and deletes it afterwards, so tests are repeatable and do not
leave residue.

The tests verify behaviour, not just status codes. In particular:
  - login failure returns the SAME message for "unknown email" and
    "wrong password" (prevents email enumeration),
  - a tampered token and an expired token are both rejected with 401,
  - registration never returns the password hash.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from jose import jwt

from app.core.config import settings
from app.core.database import SessionLocal
from app.main import app
from app.models.user import User

client = TestClient(app)

REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/login"
ME = "/api/v1/auth/me"

PASSWORD = "correct-horse-battery-staple"


# --- Helpers ---------------------------------------------------------------


def _unique_email() -> str:
    """A fresh email per test, so tests cannot collide."""
    return f"test-{uuid.uuid4().hex}@example.com"


def _register(email: str, password: str = PASSWORD):
    return client.post(REGISTER, json={"email": email, "password": password})


def _login(email: str, password: str = PASSWORD):
    return client.post(LOGIN, json={"email": email, "password": password})


def _delete_user_by_email(email: str) -> None:
    """Remove a test user. Used in finally blocks so cleanup is guaranteed."""
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(email=email).one_or_none()
        if user is not None:
            db.delete(user)
            db.commit()
    finally:
        db.close()


@pytest.fixture
def registered_user():
    """Create a registered user and guarantee deletion after the test."""
    email = _unique_email()
    response = _register(email)
    assert response.status_code == 201, response.text
    try:
        yield email, response.json()
    finally:
        _delete_user_by_email(email)


# --- Registration ----------------------------------------------------------


def test_register_success_returns_201_and_no_password_hash():
    email = _unique_email()
    try:
        response = _register(email)
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["email"] == email
        assert "id" in body
        assert body["is_active"] is True
        # The response model must not expose the hash. This is the single
        # most important assertion in the file.
        assert "password_hash" not in body
        assert "password" not in body
    finally:
        _delete_user_by_email(email)


def test_register_duplicate_email_returns_409(registered_user):
    email, _ = registered_user
    response = _register(email)
    assert response.status_code == 409
    assert response.json()["detail"] == "Email is already registered"


def test_register_invalid_email_returns_422():
    response = client.post(REGISTER, json={"email": "not-an-email", "password": PASSWORD})
    assert response.status_code == 422


def test_register_short_password_returns_422():
    response = client.post(REGISTER, json={"email": _unique_email(), "password": "short"})
    assert response.status_code == 422


# --- Login -----------------------------------------------------------------


def test_login_success_returns_token(registered_user):
    email, _ = registered_user
    response = _login(email)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    # A token is three base64 segments separated by dots.
    assert body["access_token"].count(".") == 2


def test_login_wrong_password_returns_401(registered_user):
    email, _ = registered_user
    response = _login(email, password="wrong-password-123")
    assert response.status_code == 401


def test_login_unknown_email_returns_same_message_as_wrong_password():
    """Email enumeration defence.

    The error message for "unknown email" must be identical to the one
    for "wrong password". If they differ, an attacker can discover which
    emails are registered by trying them.
    """
    unknown = _login(_unique_email(), password="whatever-1234")
    assert unknown.status_code == 401

    email = _unique_email()
    _register(email)
    try:
        wrong = _login(email, password="wrong-password-123")
        assert wrong.status_code == 401
        assert wrong.json()["detail"] == unknown.json()["detail"]
    finally:
        _delete_user_by_email(email)


# --- Protected route -------------------------------------------------------


def test_me_without_token_returns_401():
    response = client.get(ME)
    assert response.status_code == 401


def test_me_with_valid_token_returns_the_user(registered_user):
    email, _ = registered_user
    token = _login(email).json()["access_token"]

    response = client.get(ME, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["email"] == email
    assert "password_hash" not in body


def test_me_with_tampered_token_returns_401(registered_user):
    email, _ = registered_user
    token = _login(email).json()["access_token"]

    # Flip the last character of the signature
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    response = client.get(ME, headers={"Authorization": f"Bearer {tampered}"})
    assert response.status_code == 401


def test_me_with_expired_token_returns_401(registered_user):
    email, _ = registered_user

    # Build a token with the same secret and algorithm, but with an expiry
    # in the past. This exercises the real decoder without waiting.
    payload = {
        "sub": "1",
        "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
        "iat": datetime.now(timezone.utc) - timedelta(minutes=2),
    }
    expired = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)

    response = client.get(ME, headers={"Authorization": f"Bearer {expired}"})
    assert response.status_code == 401
