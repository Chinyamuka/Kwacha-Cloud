"""Tests for the pricing collector.

Mocked HTTP, real database. Each test uses a unique region or source
string so it can clean up exactly the rows it created, leaving no
residue for other tests.

The five properties these tests prove:

  1. A successful run inserts rows.
  2. A second run with unchanged data inserts nothing (idempotent).
  3. A changed price inserts a new row (history preserved).
  4. An upstream error writes nothing and leaves existing rows intact.
  5. FX follows the same idempotency rule: unchanged + recent -> skip,
     changed -> insert.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import httpx
import pytest

from app.core.database import SessionLocal
from app.models.fx_rate import FxRate
from app.models.price_catalog import PriceCatalog
from app.services import pricing_collector as collector
from app.services.http_client import UpstreamError


def _unique_region() -> str:
    return f"test-region-{uuid.uuid4().hex[:8]}"


def _azure_payload(region: str, price: float) -> dict:
    return {
        "Items": [
            {
                "armRegionName": region,
                "serviceName": "Virtual Machines",
                "skuName": "Standard_B2s",
                "unitOfMeasure": "1 Hour",
                "retailPrice": price,
            }
        ],
        "NextPageLink": None,
    }


def _mock_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def _cleanup_region(region: str) -> None:
    db = SessionLocal()
    try:
        db.query(PriceCatalog).filter_by(region=region).delete(
            synchronize_session=False
        )
        db.commit()
    finally:
        db.close()


def _cleanup_fx_source(source: str) -> None:
    db = SessionLocal()
    try:
        db.query(FxRate).filter_by(source=source).delete(
            synchronize_session=False
        )
        db.commit()
    finally:
        db.close()


# --- Property 1: first run inserts ----------------------------------------


def test_first_run_inserts_a_row(monkeypatch):
    region = _unique_region()

    def fake_get_json(url, params=None):
        return _azure_payload(region, 0.0416)

    monkeypatch.setattr(collector, "get_json", fake_get_json)

    db = SessionLocal()
    try:
        result = collector.collect_azure_prices(db)
        assert result.ok, result.error
        assert result.inserted == 1
        rows = db.query(PriceCatalog).filter_by(region=region).all()
        assert len(rows) == 1
        assert rows[0].price_usd == Decimal("0.0416")
        assert rows[0].service == "compute"
        assert rows[0].unit == "per_hour"
    finally:
        db.close()
        _cleanup_region(region)


# --- Property 2: second run skips unchanged -------------------------------


def test_second_run_skips_unchanged_price(monkeypatch):
    region = _unique_region()

    def fake_get_json(url, params=None):
        return _azure_payload(region, 0.0416)

    monkeypatch.setattr(collector, "get_json", fake_get_json)

    db = SessionLocal()
    try:
        r1 = collector.collect_azure_prices(db)
        assert r1.inserted == 1

        r2 = collector.collect_azure_prices(db)
        assert r2.ok
        assert r2.inserted == 0
        assert r2.skipped == 1

        rows = db.query(PriceCatalog).filter_by(region=region).all()
        assert len(rows) == 1, "second run duplicated the row"
    finally:
        db.close()
        _cleanup_region(region)


# --- Property 3: changed price inserts a new row --------------------------


def test_changed_price_inserts_a_new_row(monkeypatch):
    region = _unique_region()
    state = {"price": 0.0416}

    def fake_get_json(url, params=None):
        return _azure_payload(region, state["price"])

    monkeypatch.setattr(collector, "get_json", fake_get_json)

    db = SessionLocal()
    try:
        r1 = collector.collect_azure_prices(db)
        assert r1.inserted == 1

        state["price"] = 0.0520
        r2 = collector.collect_azure_prices(db)
        assert r2.inserted == 1

        rows = (
            db.query(PriceCatalog)
            .filter_by(region=region)
            .order_by(PriceCatalog.retrieved_at.asc())
            .all()
        )
        assert len(rows) == 2
        assert rows[0].price_usd == Decimal("0.0416")
        assert rows[1].price_usd == Decimal("0.052")
    finally:
        db.close()
        _cleanup_region(region)


# --- Property 4: upstream error writes nothing ----------------------------


def test_upstream_error_writes_nothing_and_preserves_existing(monkeypatch):
    region = _unique_region()

    # Seed one row directly so we can prove it survives a failed run.
    db = SessionLocal()
    try:
        db.add(PriceCatalog(
            provider="azure", region=region, service="compute",
            sku="Standard_B2s", unit="per_hour",
            price_usd=Decimal("0.0416"),
            retrieved_at=datetime.now(timezone.utc) - timedelta(hours=48),
        ))
        db.commit()

        def fake_get_json_fail(url, params=None):
            raise UpstreamError("simulated 500")

        monkeypatch.setattr(collector, "get_json", fake_get_json_fail)

        result = collector.collect_azure_prices(db)
        assert result.ok is False
        assert result.inserted == 0
        assert result.error

        rows = db.query(PriceCatalog).filter_by(region=region).all()
        assert len(rows) == 1, "a failed run modified the database"
    finally:
        db.close()
        _cleanup_region(region)


# --- Property 5: FX idempotency -------------------------------------------


def test_fx_first_run_inserts(monkeypatch):
    source = f"test-{uuid.uuid4().hex[:8]}"

    def fake_get_json(url, params=None):
        return {"rates": {"ZMW": 27.5}}

    monkeypatch.setattr(collector, "get_json", fake_get_json)
    # Point the collector at our unique source string by patching FX_URL
    # so cleanup can find the row.
    monkeypatch.setattr(collector, "FX_URL", source)

    db = SessionLocal()
    try:
        result = collector.collect_fx_rate(db)
        assert result.ok, result.error
        assert result.inserted == 1
        row = db.query(FxRate).filter_by(source=source).one()
        assert row.rate == Decimal("27.5")
        assert row.base_currency == "USD"
        assert row.quote_currency == "ZMW"
    finally:
        db.close()
        _cleanup_fx_source(source)


def test_fx_second_run_skips_unchanged(monkeypatch):
    source = f"test-{uuid.uuid4().hex[:8]}"

    def fake_get_json(url, params=None):
        return {"rates": {"ZMW": 27.5}}

    monkeypatch.setattr(collector, "get_json", fake_get_json)
    monkeypatch.setattr(collector, "FX_URL", source)

    db = SessionLocal()
    try:
        r1 = collector.collect_fx_rate(db)
        assert r1.inserted == 1

        r2 = collector.collect_fx_rate(db)
        assert r2.ok
        assert r2.inserted == 0
        assert r2.skipped == 1

        rows = db.query(FxRate).filter_by(source=source).all()
        assert len(rows) == 1
    finally:
        db.close()
        _cleanup_fx_source(source)


def test_fx_changed_rate_inserts(monkeypatch):
    source = f"test-{uuid.uuid4().hex[:8]}"
    state = {"rate": 27.5}

    def fake_get_json(url, params=None):
        return {"rates": {"ZMW": state["rate"]}}

    monkeypatch.setattr(collector, "get_json", fake_get_json)
    monkeypatch.setattr(collector, "FX_URL", source)

    db = SessionLocal()
    try:
        collector.collect_fx_rate(db)
        state["rate"] = 28.2
        result = collector.collect_fx_rate(db)
        assert result.inserted == 1
        rows = (
            db.query(FxRate)
            .filter_by(source=source)
            .order_by(FxRate.retrieved_at.asc())
            .all()
        )
        assert len(rows) == 2
        assert rows[0].rate == Decimal("27.5")
        assert rows[1].rate == Decimal("28.2")
    finally:
        db.close()
        _cleanup_fx_source(source)


def test_fx_upstream_error_writes_nothing(monkeypatch):
    source = f"test-{uuid.uuid4().hex[:8]}"

    def fake_get_json_fail(url, params=None):
        raise UpstreamError("simulated FX outage")

    monkeypatch.setattr(collector, "get_json", fake_get_json_fail)
    monkeypatch.setattr(collector, "FX_URL", source)

    db = SessionLocal()
    try:
        result = collector.collect_fx_rate(db)
        assert result.ok is False
        assert result.inserted == 0
        rows = db.query(FxRate).filter_by(source=source).all()
        assert len(rows) == 0
    finally:
        db.close()
        _cleanup_fx_source(source)
