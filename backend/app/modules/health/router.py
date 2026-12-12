"""Health check route used by deployments and uptime monitors."""

import time
from importlib.metadata import PackageNotFoundError, version

from fastapi import APIRouter

from app.core.config import get_settings
from app.modules.health.schemas import HealthResponse

router = APIRouter(prefix="/health", tags=["health"])

PACKAGE_NAME = "recall-ai-backend"
FALLBACK_VERSION = "0.0.0"

# A monotonic clock is unaffected by system clock changes, so uptime never goes backwards.
_STARTED_AT = time.monotonic()


def _get_uptime_seconds() -> int:
    """Whole seconds since this module was imported (the app process started)."""
    return int(time.monotonic() - _STARTED_AT)


def _get_version() -> str:
    """Installed version of the backend package, or the fallback when it is not installed."""
    try:
        return version(PACKAGE_NAME)
    except PackageNotFoundError:
        return FALLBACK_VERSION


@router.get("", summary="Check the service is running", response_model=HealthResponse)
def check_health() -> HealthResponse:
    """Report that the service is up."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        environment=settings.environment,
        version=_get_version(),
        uptime_seconds=_get_uptime_seconds(),
    )
