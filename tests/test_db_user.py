"""Proves the app can insert and read a User through SQLAlchemy.

Uses the real database (the one in Docker). This is an integration test,
not a unit test; that is intentional, because the point is to prove the
migration and the session wiring work end to end.
"""

from app.core.database import SessionLocal
from app.models.user import User


def test_insert_and_read_user() -> None:
    db = SessionLocal()
    try:
        user = User(email="test@example.com", password_hash="not-a-real-hash")
        db.add(user)
        db.commit()
        db.refresh(user)

        assert user.id is not None
        assert user.email == "test@example.com"
        assert user.is_active is True
        assert user.created_at is not None

        fetched = db.query(User).filter_by(email="test@example.com").one()
        assert fetched.id == user.id

        # Clean up so the test is repeatable
        db.delete(fetched)
        db.commit()
    finally:
        db.close()
