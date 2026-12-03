"""Topic history endpoint and Postgres TLS mode regressions."""
from datetime import datetime, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user
from app.core.database import db_ssl_mode
from app.core.config import Settings
from app.main import app
from app.core.database import get_db_pool


def test_db_ssl_mode_defaults_to_verify_full() -> None:
    assert db_ssl_mode() == "verify-full"


def test_db_ssl_mode_passthrough_and_fallback(monkeypatch) -> None:
    monkeypatch.setattr("app.core.database.get_settings", lambda: Settings(supabase_db_ssl_mode="verify-ca"))
    assert db_ssl_mode() == "verify-ca"
    monkeypatch.setattr("app.core.database.get_settings", lambda: Settings(supabase_db_ssl_mode="bogus"))
    assert db_ssl_mode() == "verify-full"


def test_topic_history_lists_owned_jobs_newest_first():
    now = datetime.now(timezone.utc)
    rows = [
        {"id": uuid4(), "topic": "Photosynthesis", "education_level": "class_9_10",
         "language_mode": "hi-en", "status": "completed", "created_at": now,
         "updated_at": now, "duration_seconds": 240.0},
        {"id": uuid4(), "topic": "Quadratic Equations", "education_level": "class_10",
         "language_mode": "hi-en", "status": "queued", "created_at": now,
         "updated_at": now, "duration_seconds": None},
    ]

    class Pool:
        async def fetch(self, sql, *args):
            assert "user_id = $1" in sql
            assert args[0] == "student"
            return rows

    app.dependency_overrides[get_current_user] = lambda: {"id": "student"}
    app.dependency_overrides[get_db_pool] = lambda: Pool()
    try:
        response = TestClient(app).get("/api/topics")
        assert response.status_code == 200
        topics = response.json()["topics"]
        assert len(topics) == 2
        assert topics[0]["topic"] == "Photosynthesis"
        assert topics[1]["status"] == "queued"
    finally:
        app.dependency_overrides.clear()


def test_topic_history_requires_auth():
    response = TestClient(app).get("/api/topics")
    assert response.status_code == 401
