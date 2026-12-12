import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.modules.health import router as health_router


def test_health_reports_whole_seconds_since_start_rounded_down(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = create_app()
    app.state.started_at = 100.0
    monkeypatch.setattr(health_router, "monotonic", lambda: 190.7)
    client = TestClient(app)

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["uptime_seconds"] == 90


def test_health_reports_zero_uptime_right_after_start(monkeypatch: pytest.MonkeyPatch) -> None:
    app = create_app()
    app.state.started_at = 100.0
    monkeypatch.setattr(health_router, "monotonic", lambda: 100.0)
    client = TestClient(app)

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["uptime_seconds"] == 0


def test_health_uptime_grows_between_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    app = create_app()
    app.state.started_at = 100.0
    now = {"value": 105.2}
    monkeypatch.setattr(health_router, "monotonic", lambda: now["value"])
    client = TestClient(app)

    first = client.get("/api/v1/health").json()["uptime_seconds"]
    now["value"] = 112.9
    second = client.get("/api/v1/health").json()["uptime_seconds"]

    assert (first, second) == (5, 12)
