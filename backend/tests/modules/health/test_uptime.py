from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.modules.health import router as health_router


def _fake_clock(monkeypatch: pytest.MonkeyPatch, started_at: float) -> list[float]:
    """Pin the start time and return a one-item list holding the clock's current reading."""
    now = [started_at]
    monkeypatch.setattr(health_router, "_STARTED_AT", started_at)
    monkeypatch.setattr(health_router, "time", SimpleNamespace(monotonic=lambda: now[0]))
    return now


def test_health_reports_uptime_as_non_negative_integer() -> None:
    client = TestClient(create_app())

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    uptime = response.json()["uptime_seconds"]
    assert type(uptime) is int
    assert uptime >= 0


def test_health_uptime_is_whole_seconds_truncated(monkeypatch: pytest.MonkeyPatch) -> None:
    now = _fake_clock(monkeypatch, started_at=1000.0)
    now[0] = 1125.9
    client = TestClient(create_app())

    response = client.get("/api/v1/health")

    assert response.json()["uptime_seconds"] == 125


def test_health_uptime_is_zero_right_after_start(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_clock(monkeypatch, started_at=1000.0)
    client = TestClient(create_app())

    response = client.get("/api/v1/health")

    assert response.json()["uptime_seconds"] == 0


def test_health_uptime_increases_as_the_clock_advances(monkeypatch: pytest.MonkeyPatch) -> None:
    now = _fake_clock(monkeypatch, started_at=1000.0)
    client = TestClient(create_app())

    first = client.get("/api/v1/health").json()["uptime_seconds"]
    now[0] = 1030.0
    second = client.get("/api/v1/health").json()["uptime_seconds"]

    assert first == 0
    assert second == 30
