"""Tests for the business profile endpoints.

These are integration tests: real app, real database (the dev database
in Docker). Each test creates two users so that the ownership boundary
can be tested directly, and deletes them afterwards, which cascades to
their profiles.

The security-critical properties, stated as assertions:

  - a profile is always owned by the token's user, never by a
    client-supplied user_id (mass assignment is impossible),
  - user B receives 404 for user A's profile on GET, PATCH, and DELETE
    (not 403: the API reveals nothing about other users' data),
  - B's list never contains A's profiles,
  - every endpoint returns 401 without a token.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.main import app
from app.models.business_profile import BusinessProfile
from app.models.user import User

client = TestClient(app)

PASSWORD = "correct-horse-battery-staple"
PROFILES = "/api/v1/profiles"

VALID_PAYLOAD = {
    "organization_name": "Test School",
    "sector": "school",
    "num_users": 20,
    "workload_types": ["website", "storage"],
    "data_volume_gb": "200.00",
    "budget_zmw_monthly": "1500.00",
    "uptime_requirement": "medium",
    "internet_quality": "fair",
    "data_sensitivity": "personal",
}


# --- Helpers ---------------------------------------------------------------


def _unique_email() -> str:
    return f"test-{uuid.uuid4().hex}@example.com"


def _register_and_login() -> tuple[int, dict[str, str]]:
    """Create a user and return (user_id, auth headers)."""
    email = _unique_email()
    r = client.post(
        "/api/v1/auth/register", json={"email": email, "password": PASSWORD}
    )
    assert r.status_code == 201, r.text
    user_id = r.json()["id"]

    r = client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}
    )
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    return user_id, {"Authorization": f"Bearer {token}"}


def _cleanup_users(user_ids: list[int]) -> None:
    db = SessionLocal()
    try:
        db.query(BusinessProfile).filter(
            BusinessProfile.user_id.in_(user_ids)
        ).delete(synchronize_session=False)
        db.query(User).filter(User.id.in_(user_ids)).delete(
            synchronize_session=False
        )
        db.commit()
    finally:
        db.close()


@pytest.fixture
def two_users():
    """Two independent users, with cleanup guaranteed."""
    id_a, hdr_a = _register_and_login()
    id_b, hdr_b = _register_and_login()
    try:
        yield (id_a, hdr_a), (id_b, hdr_b)
    finally:
        _cleanup_users([id_a, id_b])


@pytest.fixture
def profile_a(two_users):
    """A profile owned by user A, plus user A and B identities."""
    (id_a, hdr_a), (id_b, hdr_b) = two_users
    r = client.post(PROFILES, json=VALID_PAYLOAD, headers=hdr_a)
    assert r.status_code == 201, r.text
    return r.json(), (id_a, hdr_a), (id_b, hdr_b)


# --- Creation --------------------------------------------------------------


def test_create_profile_is_owned_by_token_user(two_users):
    (id_a, hdr_a), _ = two_users
    r = client.post(PROFILES, json=VALID_PAYLOAD, headers=hdr_a)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["user_id"] == id_a
    assert body["organization_name"] == "Test School"
    assert body["workload_types"] == ["website", "storage"]


def test_create_profile_ignores_client_supplied_user_id(two_users):
    """Mass-assignment guard.

    A client that sends user_id in the payload must not be able to
    create a profile owned by another user. The schema has no user_id
    field, so Pydantic drops it; the server sets ownership from the
    token.
    """
    (id_a, hdr_a), (id_b, _) = two_users
    payload = {**VALID_PAYLOAD, "user_id": id_b}
    r = client.post(PROFILES, json=payload, headers=hdr_a)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["user_id"] == id_a, "mass assignment succeeded"
    assert body["user_id"] != id_b


def test_create_profile_invalid_sector_returns_422(two_users):
    _, hdr_a = two_users[0]
    r = client.post(
        PROFILES, json={**VALID_PAYLOAD, "sector": "not-a-sector"}, headers=hdr_a
    )
    assert r.status_code == 422


def test_create_profile_zero_users_returns_422(two_users):
    _, hdr_a = two_users[0]
    r = client.post(PROFILES, json={**VALID_PAYLOAD, "num_users": 0}, headers=hdr_a)
    assert r.status_code == 422


def test_create_profile_empty_workloads_returns_422(two_users):
    _, hdr_a = two_users[0]
    r = client.post(
        PROFILES, json={**VALID_PAYLOAD, "workload_types": []}, headers=hdr_a
    )
    assert r.status_code == 422


def test_create_profile_negative_data_volume_returns_422(two_users):
    _, hdr_a = two_users[0]
    r = client.post(
        PROFILES, json={**VALID_PAYLOAD, "data_volume_gb": "-1"}, headers=hdr_a
    )
    assert r.status_code == 422


# --- Read ------------------------------------------------------------------


def test_owner_can_read_own_profile(profile_a):
    profile, (_, hdr_a), _ = profile_a
    r = client.get(f"{PROFILES}/{profile['id']}", headers=hdr_a)
    assert r.status_code == 200, r.text
    assert r.json()["id"] == profile["id"]


def test_other_user_gets_404_on_read(profile_a):
    profile, _, (_, hdr_b) = profile_a
    r = client.get(f"{PROFILES}/{profile['id']}", headers=hdr_b)
    assert r.status_code == 404, f"expected 404, got {r.status_code}"


def test_list_returns_only_own_profiles(profile_a):
    profile, (_, hdr_a), (_, hdr_b) = profile_a

    r_a = client.get(PROFILES, headers=hdr_a)
    assert r_a.status_code == 200
    assert any(p["id"] == profile["id"] for p in r_a.json())

    r_b = client.get(PROFILES, headers=hdr_b)
    assert r_b.status_code == 200
    assert all(p["id"] != profile["id"] for p in r_b.json()), "B sees A's profile"


# --- Update ----------------------------------------------------------------


def test_owner_can_partially_update(profile_a):
    profile, (_, hdr_a), _ = profile_a
    r = client.patch(
        f"{PROFILES}/{profile['id']}", json={"num_users": 25}, headers=hdr_a
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["num_users"] == 25
    # Unrelated fields unchanged
    assert body["sector"] == "school"
    assert body["organization_name"] == "Test School"


def test_owner_can_clear_optional_field_with_null(profile_a):
    """exclude_unset, not exclude_none: an explicit null clears a field."""
    profile, (_, hdr_a), _ = profile_a
    assert profile["budget_zmw_monthly"] == "1500.00"
    r = client.patch(
        f"{PROFILES}/{profile['id']}",
        json={"budget_zmw_monthly": None},
        headers=hdr_a,
    )
    assert r.status_code == 200, r.text
    assert r.json()["budget_zmw_monthly"] is None


def test_other_user_gets_404_on_update(profile_a):
    profile, _, (_, hdr_b) = profile_a
    r = client.patch(
        f"{PROFILES}/{profile['id']}", json={"num_users": 99}, headers=hdr_b
    )
    assert r.status_code == 404, f"expected 404, got {r.status_code}"


# --- Delete ----------------------------------------------------------------


def test_owner_can_delete(profile_a):
    profile, (_, hdr_a), _ = profile_a
    r = client.delete(f"{PROFILES}/{profile['id']}", headers=hdr_a)
    assert r.status_code == 204, r.text
    r = client.get(f"{PROFILES}/{profile['id']}", headers=hdr_a)
    assert r.status_code == 404


def test_other_user_gets_404_on_delete(profile_a):
    profile, _, (_, hdr_b) = profile_a
    r = client.delete(f"{PROFILES}/{profile['id']}", headers=hdr_b)
    assert r.status_code == 404, f"expected 404, got {r.status_code}"


# --- Authentication --------------------------------------------------------


@pytest.mark.parametrize(
    "method,path",
    [
        ("post", PROFILES),
        ("get", PROFILES),
        ("get", f"{PROFILES}/1"),
        ("patch", f"{PROFILES}/1"),
        ("delete", f"{PROFILES}/1"),
    ],
)
def test_all_endpoints_require_auth(method, path):
    r = getattr(client, method)(path)
    assert r.status_code == 401, f"{method.upper()} {path} returned {r.status_code}"
