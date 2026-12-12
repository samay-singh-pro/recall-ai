"""Response shapes for the health module."""

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Result of a health check."""

    status: str = Field(description="'ok' when the service is running")
    app_name: str = Field(description="Name of the running application")
    environment: str = Field(description="Deployment environment, e.g. development")
    version: str = Field(
        description="Installed version of the backend package, or '0.0.0' if not installed"
    )
    uptime_seconds: int = Field(
        ge=0, description="Whole seconds since the app started (rounded down)"
    )
