"""FastAPI application entry point."""

from fastapi import FastAPI

from app.api.auth import router as auth_router
from app.api.profiles import router as profiles_router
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

app.include_router(auth_router, prefix="/api/v1/auth")
app.include_router(profiles_router, prefix="/api/v1/profiles")


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness probe."""
    return {"status": "ok", "environment": settings.environment}
