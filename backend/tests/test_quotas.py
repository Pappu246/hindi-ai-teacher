"""Quota enforcement regressions. Mocked connection only; real Postgres
advisory-lock behaviour remains unverified against a live database."""
import asyncio
import json
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user
from app.core.database import get_db_pool
from app.core.config import Settings
from app.main import app
from app.services.quotas import QuotaExceeded, QuotaService


class FakeConnection:
    """Emulates the quota SQL with an asyncio lock standing in for the
    transaction-level advisory lock. The lock is released by the test when
    the first transaction 'commits' (after check_and_reserve returns)."""

    def __init__(self, settings: Settings, *, active_base: int, daily_base: int = 0) -> None:
        self.settings = settings
        self._lock = asyncio.Lock()
        self._active_base = active_base
        self._daily_base = daily_base
        self.inserts: list[dict] = []

    @property
    def active_count(self) -> int:
        return self._active_base + len(self.inserts)

    async def fetchval(self, sql: str, *args):
        if "pg_advisory_xact_lock" in sql:
            await self._lock.acquire()  # blocking, like the real xact lock
            return True
        if "status = ANY" in sql:
            return self.active_count
        if "created_at >=" in sql:
            return self._daily_base + len(self.inserts)
        raise AssertionError(f"Unexpected fetchval: {sql}")

    async def fetchrow(self, sql: str, *args):
        if "INSERT INTO public.generation_jobs" in sql:
            self.inserts.append({"user_id": args[0], "topic": args[1]})
            return {
                "id": "123e4567-e89b-12d3-a456-426614174000", "topic": args[1],
                "education_level": args[2], "language_mode": args[3],
                "status": "queued", "created_at": datetime.now(timezone.utc),
            }
        raise AssertionError(f"Unexpected fetchrow: {sql}")

    def release_lock(self) -> None:
        if self._lock.locked():
            self._lock.release()

    class _Tx:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

    def transaction(self):
        return self._Tx()


@pytest.mark.asyncio
async def test_insert_succeeds_under_both_limits():
    settings = Settings(quota_max_active_jobs=5, quota_daily_jobs=20)
    connection = FakeConnection(settings, active_base=2, daily_base=3)
    row = await QuotaService(settings).check_and_reserve(
        connection, "student", topic="Photosynthesis", education_level="class_9_10",
        language_mode="hi-en", scope_context_json=json.dumps({"mode": "open_topic"}),
    )
    assert row["status"] == "queued"
    assert len(connection.inserts) == 1


@pytest.mark.asyncio
async def test_active_cap_blocks_new_job():
    settings = Settings(quota_max_active_jobs=2, quota_daily_jobs=20)
    connection = FakeConnection(settings, active_base=2)
    with pytest.raises(QuotaExceeded) as caught:
        await QuotaService(settings).check_and_reserve(
            connection, "student", topic="Photosynthesis", education_level="class_9_10",
            language_mode="hi-en", scope_context_json="{}",
        )
    assert caught.value.limit_name == "active_jobs"
    assert connection.inserts == []


@pytest.mark.asyncio
async def test_daily_budget_blocks_new_job():
    settings = Settings(quota_max_active_jobs=5, quota_daily_jobs=3)
    connection = FakeConnection(settings, active_base=0, daily_base=3)
    with pytest.raises(QuotaExceeded) as caught:
        await QuotaService(settings).check_and_reserve(
            connection, "student", topic="Photosynthesis", education_level="class_9_10",
            language_mode="hi-en", scope_context_json="{}",
        )
    assert caught.value.limit_name == "daily_jobs"
    assert connection.inserts == []


@pytest.mark.asyncio
async def test_concurrent_requests_serialize_and_second_hits_cap():
    """Two concurrent creations at the cap boundary: the advisory lock makes
    the second re-check counts after the first insert, so exactly one wins."""
    settings = Settings(quota_max_active_jobs=2, quota_daily_jobs=20)
    connection = FakeConnection(settings, active_base=1)
    service = QuotaService(settings)
    payload = dict(topic="Photosynthesis", education_level="class_9_10",
                   language_mode="hi-en", scope_context_json="{}")

    async def attempt() -> str:
        return await service.check_and_reserve(connection, "student", **payload)

    # First request acquires the advisory lock, checks, inserts and returns
    # still holding the lock (the transaction commit would release it).
    first = await attempt()
    # Start the second request while the lock is still held: it blocks.
    second_task = asyncio.create_task(attempt())
    await asyncio.sleep(0)
    # Simulate the first transaction committing (releasing the lock).
    connection.release_lock()
    # The second request now re-checks counts and hits the active cap.
    with pytest.raises(QuotaExceeded) as caught:
        await second_task
    assert caught.value.limit_name == "active_jobs"
    assert len(connection.inserts) == 1
    assert first["status"] == "queued"


def _quota_pool(connection: FakeConnection):
    class _Ctx:
        async def __aenter__(self):
            return connection

        async def __aexit__(self, *exc):
            return False

    class Pool:
        def acquire(self):
            return _Ctx()

    return Pool()


def test_route_returns_429_when_quota_exceeded(monkeypatch):
    monkeypatch.setattr("app.tasks.pipeline.generate_topic.delay", lambda *a, **k: "stubbed")
    settings = Settings(quota_max_active_jobs=1, quota_daily_jobs=20)
    monkeypatch.setattr("app.services.quotas.get_settings", lambda: settings)
    connection = FakeConnection(settings, active_base=1)
    app.dependency_overrides[get_current_user] = lambda: {"id": "student"}
    app.dependency_overrides[get_db_pool] = lambda: _quota_pool(connection)
    try:
        response = TestClient(app).post("/api/topics", json={
            "topic": "Photosynthesis", "education_level": "class_9_10",
        })
        assert response.status_code == 429
        assert "quota" in response.json()["detail"].lower()
    finally:
        app.dependency_overrides.clear()


def test_route_accepts_request_under_quota(monkeypatch):
    monkeypatch.setattr("app.tasks.pipeline.generate_topic.delay", lambda *a, **k: "stubbed")
    settings = Settings(quota_max_active_jobs=5, quota_daily_jobs=20)
    monkeypatch.setattr("app.services.quotas.get_settings", lambda: settings)
    connection = FakeConnection(settings, active_base=0)
    app.dependency_overrides[get_current_user] = lambda: {"id": "student"}
    app.dependency_overrides[get_db_pool] = lambda: _quota_pool(connection)
    try:
        response = TestClient(app).post("/api/topics", json={
            "topic": "Photosynthesis", "education_level": "class_9_10",
        })
        assert response.status_code == 202
        assert response.json()["status"] == "queued"
    finally:
        app.dependency_overrides.clear()
