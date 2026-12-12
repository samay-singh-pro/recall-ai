"""Health check route used by deployments and uptime monitors."""

from importlib.metadata import PackageNotFoundError, version
from time import monotonic

from fastapi import APIRouter, Request

from app.core.config import get_settings
from app.modules.health.schemas import HealthResponse

router = APIRouter(prefix="/health", tags=["health"])

PACKAGE_NAME = "recall-ai-backend"
FALLBACK_VERSION = "0.0.0"


def _get_version() -> str:
    """Installed version of the backend package, or the fallback when it is not installed."""
    try:
        return version(PACKAGE_NAME)
    except PackageNotFoundError:
        return FALLBACK_VERSION


def _get_uptime_seconds(started_at: float) -> int:
    """Whole seconds since `started_at` (a monotonic clock reading), rounded down."""
    return int(monotonic() - started_at)


@router.get("", summary="Check the service is running", response_model=HealthResponse)
def check_health(request: Request) -> HealthResponse:
    """Report that the service is up, its version and how long it has been running."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        environment=settings.environment,
        version=_get_version(),
        uptime_seconds=_get_uptime_seconds(request.app.state.started_at),
    )
