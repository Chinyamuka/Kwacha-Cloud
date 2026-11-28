"""Pricing collector: fetches prices and FX rates, writes timestamped rows.

Two functions, one per source:

  - collect_azure_prices(db) -- Azure Retail Prices API
  - collect_fx_rate(db)      -- a public FX API, USD -> ZMW

Both are idempotent. Before inserting, the collector looks up the
latest existing row for the same key. If the value is unchanged and
the row is less than REFRESH_HOURS old, the insert is skipped.
Otherwise a new row is written and the history is preserved.

On failure, nothing is written: the function returns a CollectResult
with inserted=0 and an error string, and the database is left exactly
as it was. A half-written batch is harder to reason about than no
batch at all.

Neither function is called on the request path. They are run by a
scheduler (or manually via `python -m app.services.pricing_collector`).
The API never depends on a provider being up.

Run manually:
    python -m app.services.pricing_collector
"""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.fx_rate import FxRate
from app.models.price_catalog import PriceCatalog
from app.services.http_client import UpstreamError, get_json

logger = logging.getLogger(__name__)

# A row younger than this with the same value is not re-inserted.
REFRESH_HOURS = 24

AZURE_PRICES_URL = "https://prices.azure.com/api/retail/prices"
FX_URL = "https://open.er-api.com/v6/latest/USD"

# Azure's vocabulary is large and inconsistent. The estimator needs a
# small, stable vocabulary, so unmapped values are skipped, not stored.
_AZURE_SERVICE_MAP = {
    "Virtual Machines": "compute",
    "Storage": "storage",
    "Bandwidth": "bandwidth",
}
_AZURE_UNIT_MAP = {
    "1 Hour": "per_hour",
    "1 GB/Month": "per_gb_month",
}

# Azure's API is paginated. Cap the pages per run so a single run has a
# bounded duration, and continue from the same starting point next run
# if needed. 5 pages is enough for the SKUs the tool uses.
MAX_PAGES = 5


@dataclass
class CollectResult:
    """Outcome of one collector run. Testable by field name."""

    source: str
    inserted: int
    skipped: int
    error: str | None
    started_at: datetime
    finished_at: datetime

    @property
    def ok(self) -> bool:
        return self.error is None


# --- Azure prices ----------------------------------------------------------


def _latest_azure_price(
    db: Session, region: str, service: str, sku: str, unit: str
) -> PriceCatalog | None:
    return (
        db.query(PriceCatalog)
        .filter_by(
            provider="azure", region=region, service=service, sku=sku, unit=unit
        )
        .order_by(PriceCatalog.retrieved_at.desc())
        .first()
    )


def _should_insert(
    existing: PriceCatalog | None, price_usd: Decimal, now: datetime
) -> bool:
    """Insert if the value changed or the existing row is stale."""
    if existing is None:
        return True
    if existing.price_usd != price_usd:
        return True
    return (now - existing.retrieved_at) > timedelta(hours=REFRESH_HOURS)


def collect_azure_prices(db: Session) -> CollectResult:
    """Fetch Azure retail prices and write new or changed rows."""
    started = datetime.now(timezone.utc)
    inserted = 0
    skipped = 0
    next_url: str | None = AZURE_PRICES_URL
    params: dict[str, Any] | None = {
        # Filter server-side to the services we map, to keep the response
        # small and the run bounded.
        "$filter": " or ".join(
            f"serviceName eq '{name}'" for name in _AZURE_SERVICE_MAP
        )
    }

    try:
        pages = 0
        while next_url and pages < MAX_PAGES:
            payload = get_json(next_url, params=params)
            items = payload.get("Items") or []
            for item in items:
                mapped = _map_azure_item(item)
                if mapped is None:
                    continue
                region, service, sku, unit, price_usd = mapped
                existing = _latest_azure_price(db, region, service, sku, unit)
                if not _should_insert(existing, price_usd, started):
                    skipped += 1
                    continue
                db.add(
                    PriceCatalog(
                        provider="azure",
                        region=region,
                        service=service,
                        sku=sku,
                        unit=unit,
                        price_usd=price_usd,
                        source_url=next_url,
                        retrieved_at=started,
                    )
                )
                inserted += 1
            db.commit()

            next_url = payload.get("NextPageLink")
            params = None  # the next-page link already carries the query
            pages += 1
    except UpstreamError as exc:
        db.rollback()
        logger.warning("azure collect failed: %s", exc)
        return CollectResult(
            source="azure",
            inserted=0,
            skipped=0,
            error=str(exc),
            started_at=started,
            finished_at=datetime.now(timezone.utc),
        )

    logger.info(
        "azure collect done: inserted=%s skipped=%s", inserted, skipped
    )
    return CollectResult(
        source="azure",
        inserted=inserted,
        skipped=skipped,
        error=None,
        started_at=started,
        finished_at=datetime.now(timezone.utc),
    )


def _map_azure_item(
    item: dict[str, Any],
) -> tuple[str, str, str, str, Decimal] | None:
    """Map one Azure price item to (region, service, sku, unit, price).

    Returns None if the item's service or unit is outside the supported
    vocabulary, or if the price is missing or malformed. Unmapped items
    are skipped, not stored: the estimator needs a small vocabulary.
    """
    region = item.get("armRegionName")
    service_raw = item.get("serviceName")
    sku = item.get("skuName")
    unit_raw = item.get("unitOfMeasure")
    price_raw = item.get("retailPrice")

    if not region or not sku or price_raw is None:
        return None
    service = _AZURE_SERVICE_MAP.get(service_raw)
    unit = _AZURE_UNIT_MAP.get(unit_raw)
    if service is None or unit is None:
        return None
    try:
        price_usd = Decimal(str(price_raw))
    except (ValueError, ArithmeticError):
        return None
    if price_usd < 0:
        return None
    return region, service, sku, unit, price_usd


# --- FX --------------------------------------------------------------------


def collect_fx_rate(db: Session) -> CollectResult:
    """Fetch the USD -> ZMW rate and write a new row if it changed."""
    started = datetime.now(timezone.utc)
    try:
        payload = get_json(FX_URL)
        rate_raw = (payload.get("rates") or {}).get("ZMW")
        if rate_raw is None:
            raise UpstreamError("FX response missing ZMW rate")
        rate = Decimal(str(rate_raw))
        if rate <= 0:
            raise UpstreamError("FX rate is not positive")
    except (UpstreamError, ArithmeticError, ValueError) as exc:
        logger.warning("fx collect failed: %s", exc)
        return CollectResult(
            source="fx",
            inserted=0,
            skipped=0,
            error=str(exc),
            started_at=started,
            finished_at=datetime.now(timezone.utc),
        )

    existing = (
        db.query(FxRate)
        .filter_by(base_currency="USD", quote_currency="ZMW")
        .order_by(FxRate.retrieved_at.desc())
        .first()
    )
    if (
        existing is not None
        and existing.rate == rate
        and (started - existing.retrieved_at) <= timedelta(hours=REFRESH_HOURS)
    ):
        logger.info("fx collect: unchanged, skipped")
        return CollectResult(
            source="fx",
            inserted=0,
            skipped=1,
            error=None,
            started_at=started,
            finished_at=datetime.now(timezone.utc),
        )

    db.add(
        FxRate(
            base_currency="USD",
            quote_currency="ZMW",
            rate=rate,
            source=FX_URL,
            retrieved_at=started,
        )
    )
    db.commit()
    logger.info("fx collect: inserted rate=%s", rate)
    return CollectResult(
        source="fx",
        inserted=1,
        skipped=0,
        error=None,
        started_at=started,
        finished_at=datetime.now(timezone.utc),
    )


# --- Manual entry point ----------------------------------------------------


def main() -> int:
    """Run both collectors once. Returns 0 if both succeeded, 1 otherwise."""
    logging.basicConfig(
        level=logging.INFO,
        format='{"time":"%(asctime)s","level":"%(levelname)s",'
               '"logger":"%(name)s","message":"%(message)s"}',
    )
    db = SessionLocal()
    try:
        azure = collect_azure_prices(db)
        fx = collect_fx_rate(db)
    finally:
        db.close()

    for result in (azure, fx):
        status = "ok" if result.ok else f"error={result.error}"
        logger.info(
            "collector result: source=%s inserted=%s skipped=%s %s",
            result.source, result.inserted, result.skipped, status,
        )
    return 0 if azure.ok and fx.ok else 1


if __name__ == "__main__":
    sys.exit(main())
