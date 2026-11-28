"""Business profile model.

A profile is the input to every downstream feature: resource mapping,
pricing, scoring, and the report. It is owned by a user; deleting the
user deletes their profiles (ON DELETE CASCADE).

Fixed-value columns (sector, uptime, internet quality, data sensitivity)
carry CHECK constraints at the database level. The database is the last
line of defence: if invalid data cannot be inserted, it cannot corrupt
the system. Application-level validation (Pydantic) rejects bad input
earlier, with a better error message.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class BusinessProfile(Base):
    __tablename__ = "business_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    organization_name: Mapped[str | None] = mapped_column(String(200))

    sector: Mapped[str] = mapped_column(String(32), nullable=False)

    num_users: Mapped[int] = mapped_column(Integer, nullable=False)

    workload_types: Mapped[list[str]] = mapped_column(
        ARRAY(String(32)), nullable=False
    )

    data_volume_gb: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )
    budget_zmw_monthly: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2)
    )

    uptime_requirement: Mapped[str] = mapped_column(String(16), nullable=False)
    internet_quality: Mapped[str] = mapped_column(String(16), nullable=False)
    data_sensitivity: Mapped[str] = mapped_column(String(16), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        CheckConstraint(
            "sector IN ('school','clinic','retail','services','other')",
            name="ck_business_profiles_sector",
        ),
        CheckConstraint(
            "uptime_requirement IN ('low','medium','high')",
            name="ck_business_profiles_uptime",
        ),
        CheckConstraint(
            "internet_quality IN ('poor','fair','good')",
            name="ck_business_profiles_internet",
        ),
        CheckConstraint(
            "data_sensitivity IN ('public','internal','personal','sensitive')",
            name="ck_business_profiles_sensitivity",
        ),
        CheckConstraint(
            "num_users > 0",
            name="ck_business_profiles_num_users_positive",
        ),
        CheckConstraint(
            "data_volume_gb >= 0",
            name="ck_business_profiles_data_volume_non_negative",
        ),
    )
