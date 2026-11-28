"""Price catalog model.

One row per (provider, region, service, sku, unit) at a point in time.
History is preserved: a new price for the same SKU is a new row with a
new retrieved_at, not an overwrite. The unique constraint on
(provider, region, service, sku, unit, retrieved_at) allows history but
rejects an exact duplicate, so a collector that retries cannot
double-insert.

retrieved_at is set by the collector, not by the database. It should
reflect when the provider returned the price, not when the row was
written.

price_usd uses Numeric(12,6), not (12,2): cloud prices are often
fractions of a cent, and two decimal places would round them to zero.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PriceCatalog(Base):
    __tablename__ = "price_catalog"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    region: Mapped[str] = mapped_column(String(32), nullable=False)
    service: Mapped[str] = mapped_column(String(16), nullable=False)
    sku: Mapped[str] = mapped_column(String(64), nullable=False)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)

    price_usd: Mapped[Decimal] = mapped_column(
        Numeric(12, 6), nullable=False
    )

    source_url: Mapped[str | None] = mapped_column(String(500))

    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    __table_args__ = (
        CheckConstraint(
            "provider IN ('aws','azure','gcp','local')",
            name="ck_price_catalog_provider",
        ),
        CheckConstraint(
            "service IN ('compute','storage','bandwidth')",
            name="ck_price_catalog_service",
        ),
        CheckConstraint(
            "unit IN ('per_hour','per_gb_month')",
            name="ck_price_catalog_unit",
        ),
        CheckConstraint(
            "price_usd >= 0",
            name="ck_price_catalog_price_non_negative",
        ),
        UniqueConstraint(
            "provider", "region", "service", "sku", "unit", "retrieved_at",
            name="uq_price_catalog_point_in_time",
        ),
    )
