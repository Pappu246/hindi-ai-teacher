from fastapi.testclient import TestClient
from app.core.database import database
from app.main import app

client = TestClient(app)


def test_health_returns_ok() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    # Health must report real dependency state, not a static string.
    assert "database" in response.json()


def test_health_reports_database_state() -> None:
    # With no pool configured the database is reported as unconfigured.
    saved = database.pool
    database.pool = None
    try:
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["database"] == "unconfigured"
    finally:
        database.pool = saved
