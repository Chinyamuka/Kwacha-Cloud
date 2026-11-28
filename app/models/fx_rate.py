"""Exchange rate model.

One row per (base, quote) pair at a point in time. The latest row by
retrieved_at is the rate the estimator uses; if the FX API is down, the
last known row is served with a warning rather than failing.

rate uses Numeric(12,6) and has a CHECK > 0: a rate of zero or negative
is nonsense and must be rejected at the database level.

retrieved_at is set by the collector, not by the database, for the same
reason as in PriceCatalog: it records when the data was true.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Integer,
    Numeric,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class FxRate(Base):
    __tablename__ = "fx_rates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    base_currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default="USD"
    )
    quote_currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default="ZMW"
    )

    rate: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)

    source: Mapped[str | None] = mapped_column(String(200))

    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    __table_args__ = (
        CheckConstraint("rate > 0", name="ck_fx_rates_rate_positive"),
    )
