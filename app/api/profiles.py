"""Business profile endpoints.

Five endpoints, all protected by get_current_user. Every query is
scoped by user_id; a profile that belongs to another user is
indistinguishable from one that does not exist (404, not 403), so the
API reveals nothing about other users' data.

user_id is set from the authenticated user, never from the request
payload. ProfileCreate and ProfileUpdate do not have a user_id field,
so this is safe by construction as well as by code.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.business_profile import BusinessProfile
from app.models.user import User
from app.schemas.profile import ProfileCreate, ProfileResponse, ProfileUpdate

logger = logging.getLogger(__name__)

router = APIRouter(tags=["profiles"])

_NOT_FOUND = "Profile not found"


def _get_owned_profile(
    profile_id: int, user: User, db: Session
) -> BusinessProfile:
    """Fetch a profile owned by `user`, or raise 404.

    The user_id filter is the authorization check. Removing it would let
    any authenticated user read or modify any profile. The 404 (rather
    than 403) is deliberate: it does not reveal whether the profile
    exists.
    """
    profile = (
        db.query(BusinessProfile)
        .filter_by(id=profile_id, user_id=user.id)
        .one_or_none()
    )
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND
        )
    return profile


@router.post(
    "",
    response_model=ProfileResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_profile(
    payload: ProfileCreate,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BusinessProfile:
    """Create a profile owned by the authenticated user."""
    profile = BusinessProfile(
        user_id=current.id,
        **payload.model_dump(),
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    logger.info("profile created: id=%s user_id=%s", profile.id, current.id)
    return profile


@router.get("", response_model=list[ProfileResponse])
def list_profiles(
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[BusinessProfile]:
    """List only the authenticated user's profiles."""
    return (
        db.query(BusinessProfile)
        .filter_by(user_id=current.id)
        .order_by(BusinessProfile.created_at.desc())
        .all()
    )


@router.get("/{profile_id}", response_model=ProfileResponse)
def get_profile(
    profile_id: int,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BusinessProfile:
    """Return one of the authenticated user's profiles, or 404."""
    return _get_owned_profile(profile_id, current, db)


@router.patch("/{profile_id}", response_model=ProfileResponse)
def update_profile(
    profile_id: int,
    payload: ProfileUpdate,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BusinessProfile:
    """Partially update one of the authenticated user's profiles.

    Only fields the client actually sent are applied. `exclude_unset`
    (not `exclude_none`) means a client can explicitly clear an optional
    field by sending null.
    """
    profile = _get_owned_profile(profile_id, current, db)
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(profile, field, value)
    db.commit()
    db.refresh(profile)
    logger.info(
        "profile updated: id=%s user_id=%s fields=%s",
        profile.id,
        current.id,
        sorted(changes),
    )
    return profile


@router.delete("/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_profile(
    profile_id: int,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete one of the authenticated user's profiles."""
    profile = _get_owned_profile(profile_id, current, db)
    db.delete(profile)
    db.commit()
    logger.info("profile deleted: id=%s user_id=%s", profile_id, current.id)
