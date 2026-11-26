"""FastAPI application entry point."""

from fastapi import FastAPI

from app.core.config import settings
from app.core.logging import configure_logging

configure_logging()

app = FastAPI(
    title="Kwacha Cloud",
    version="0.1.0",
    description=(
        "Cloud cost estimation and migration advisory tool "
        "for Zambian SMEs, schools, and clinics."
    ),
)


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness probe.

    Deliberately does not check external services. A database blip
    should not mark the app unhealthy; readiness checks handle that.
    """
    return {"status": "ok", "environment": settings.environment}
