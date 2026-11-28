"""Request and response schemas for business profiles.

Three models, because create, update, and read have genuinely different
rules:

  - ProfileCreate: required fields, no user_id (the server sets it).
  - ProfileUpdate: every field optional; None means "leave unchanged".
  - ProfileResponse: includes id, user_id, created_at; built from ORM.

The fixed-value fields use Literal, which mirrors the database CHECK
constraints at the application layer. Pydantic rejects bad input with a
clear message before it reaches the database.

user_id is deliberately absent from ProfileCreate and ProfileUpdate.
If the client could supply it, any authenticated user could create a
profile owned by someone else (mass assignment). The server sets
user_id from the authenticated user.
"""

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Sector = Literal["school", "clinic", "retail", "services", "other"]
Uptime = Literal["low", "medium", "high"]
Internet = Literal["poor", "fair", "good"]
Sensitivity = Literal["public", "internal", "personal", "sensitive"]


class ProfileCreate(BaseModel):
    """Payload for POST /api/v1/profiles."""

    organization_name: str | None = Field(default=None, max_length=200)
    sector: Sector
    num_users: int = Field(gt=0)
    workload_types: list[str] = Field(min_length=1)
    data_volume_gb: Decimal = Field(ge=0)
    budget_zmw_monthly: Decimal | None = Field(default=None, ge=0)
    uptime_requirement: Uptime
    internet_quality: Internet
    data_sensitivity: Sensitivity


class ProfileUpdate(BaseModel):
    """Payload for PATCH /api/v1/profiles/{id}.

    Every field is optional. A field that is absent or None is left
    unchanged. An explicitly provided field is updated.
    """

    organization_name: str | None = Field(default=None, max_length=200)
    sector: Sector | None = None
    num_users: int | None = Field(default=None, gt=0)
    workload_types: list[str] | None = Field(default=None, min_length=1)
    data_volume_gb: Decimal | None = Field(default=None, ge=0)
    budget_zmw_monthly: Decimal | None = Field(default=None, ge=0)
    uptime_requirement: Uptime | None = None
    internet_quality: Internet | None = None
    data_sensitivity: Sensitivity | None = None


class ProfileResponse(BaseModel):
    """Public view of a profile."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    organization_name: str | None
    sector: Sector
    num_users: int
    workload_types: list[str]
    data_volume_gb: Decimal
    budget_zmw_monthly: Decimal | None
    uptime_requirement: Uptime
    internet_quality: Internet
    data_sensitivity: Sensitivity
    created_at: datetime
