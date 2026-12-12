from importlib.metadata import PackageNotFoundError

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.modules.health import router as health_router


def test_health_reports_installed_package_version(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(health_router, "version", lambda name: "1.2.3")
    client = TestClient(create_app())

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["version"] == "1.2.3"


def test_health_version_falls_back_to_zero_when_not_installed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_not_found(name: str) -> str:
        raise PackageNotFoundError(name)

    monkeypatch.setattr(health_router, "version", raise_not_found)
    client = TestClient(create_app())

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["version"] == "0.0.0"
