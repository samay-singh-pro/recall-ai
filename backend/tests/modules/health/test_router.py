from fastapi.testclient import TestClient

from app.main import create_app


def test_health_reports_ok_with_app_details() -> None:
    client = TestClient(create_app())

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app_name"] == "Recall AI"
    assert body["environment"] == "development"
    assert set(body) == {"status", "app_name", "environment", "version", "uptime_seconds"}
    assert isinstance(body["uptime_seconds"], int)
    assert body["uptime_seconds"] >= 0
