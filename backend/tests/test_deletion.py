"""Deletion and retention regressions. Mocked pool/storage only; live
Supabase Storage deletion and Postgres cascade remain unverified."""
import asyncio
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user
from app.core.database import get_db_pool
from app.core.config import Settings
from app.main import app
from app.services.deletion import DeletionService


class FakePool:
    def __init__(self, *, owned_jobs: dict[str, str], user_id: str) -> None:
        self.owned_jobs = owned_jobs  # job_id -> user_id
        self.user_id = user_id
        self.deleted: list[str] = []

    class _Ctx:
        def __init__(self, pool):
            self.pool = pool

        async def __aenter__(self):
            return self.pool

        async def __aexit__(self, *exc):
            return False

    def acquire(self):
        return self._Ctx(self)

    async def fetchval(self, sql, *args):
        if "DELETE FROM public.generation_jobs" in sql and "RETURNING" in sql:
            job_id, user_id = args
            if self.owned_jobs.get(str(job_id)) == user_id:
                self.deleted.append(str(job_id))
                del self.owned_jobs[str(job_id)]
                return job_id
            return None
        raise AssertionError(f"Unexpected fetchval: {sql}")

    async def fetch(self, sql, *args):
        if "SELECT id FROM public.generation_jobs" in sql:
            return [{"id": UUID(jid)} for jid in self.owned_jobs if self.owned_jobs[jid] == self.user_id]
        raise AssertionError(f"Unexpected fetch: {sql}")

    async def execute(self, sql, *args):
        if "DELETE FROM public.generation_jobs" in sql:
            job_id, user_id = args
            if self.owned_jobs.get(str(job_id)) == user_id:
                self.deleted.append(str(job_id))
                del self.owned_jobs[str(job_id)]
        return None


@pytest.mark.asyncio
async def test_delete_job_removes_row_and_cleans_storage(monkeypatch):
    job_id = uuid4()
    pool = FakePool(owned_jobs={str(job_id): "student"}, user_id="student")
    cleaned = []

    async def fake_cleanup(self, prefix):
        cleaned.append(prefix)
        return {"prefix": prefix, "deleted": 2, "errors": []}

    monkeypatch.setattr(DeletionService, "_cleanup_job_storage", fake_cleanup)
    result = await DeletionService().delete_job(pool, job_id, "student")
    assert result["deleted"] is True
    assert result["id"] == str(job_id)
    assert str(job_id) in pool.deleted
    assert cleaned == [str(job_id)]


@pytest.mark.asyncio
async def test_delete_job_not_owned_returns_not_found(monkeypatch):
    job_id = uuid4()
    pool = FakePool(owned_jobs={str(job_id): "other-user"}, user_id="student")
    async def unexpected(self, prefix):
        raise AssertionError("cleanup should not run for unowned job")
    monkeypatch.setattr(DeletionService, "_cleanup_job_storage", unexpected)
    result = await DeletionService().delete_job(pool, job_id, "student")
    assert result["deleted"] is False
    assert result["reason"] == "not_found_or_not_owned"


@pytest.mark.asyncio
async def test_storage_cleanup_failure_does_not_block_deletion(monkeypatch):
    from app.services.cleanup import StorageCleanupService

    job_id = uuid4()
    pool = FakePool(owned_jobs={str(job_id): "student"}, user_id="student")

    async def failing_delete_prefix(self, prefix, *, transport=None):
        raise RuntimeError("storage offline")

    monkeypatch.setattr(StorageCleanupService, "delete_prefix", failing_delete_prefix)
    result = await DeletionService().delete_job(pool, job_id, "student")
    # Authoritative deletion still succeeds despite storage failure.
    assert result["deleted"] is True
    assert str(job_id) in pool.deleted
    assert result["storage"]["deleted"] == 0
    assert result["storage"]["errors"]


@pytest.mark.asyncio
async def test_delete_user_jobs_purges_all_owned(monkeypatch):
    ids = [uuid4() for _ in range(3)]
    pool = FakePool(owned_jobs={str(j): "student" for j in ids}, user_id="student")
    cleaned = []

    async def fake_cleanup(self, prefix):
        cleaned.append(prefix)
        return {"prefix": prefix, "deleted": 0, "errors": []}

    monkeypatch.setattr(DeletionService, "_cleanup_job_storage", fake_cleanup)
    result = await DeletionService().delete_user_jobs(pool, "student")
    assert result["deleted"] is True
    assert result["count"] == 3
    assert len(pool.deleted) == 3
    assert len(cleaned) == 3


def test_delete_route_returns_200_and_deletes(monkeypatch):
    job_id = uuid4()
    pool = FakePool(owned_jobs={str(job_id): "student"}, user_id="student")

    async def fake_cleanup(self, prefix):
        return {"prefix": prefix, "deleted": 0, "errors": []}

    monkeypatch.setattr(DeletionService, "_cleanup_job_storage", fake_cleanup)
    app.dependency_overrides[get_current_user] = lambda: {"id": "student"}
    app.dependency_overrides[get_db_pool] = lambda: pool
    try:
        response = TestClient(app).delete(f"/api/topics/{job_id}")
        assert response.status_code == 200
        assert response.json()["deleted"] is True
    finally:
        app.dependency_overrides.clear()


def test_delete_route_returns_404_for_unowned(monkeypatch):
    job_id = uuid4()
    pool = FakePool(owned_jobs={str(job_id): "other"}, user_id="student")
    app.dependency_overrides[get_current_user] = lambda: {"id": "student"}
    app.dependency_overrides[get_db_pool] = lambda: pool
    try:
        response = TestClient(app).delete(f"/api/topics/{job_id}")
        assert response.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_delete_all_route_purges_user_jobs(monkeypatch):
    ids = [uuid4() for _ in range(2)]
    pool = FakePool(owned_jobs={str(j): "student" for j in ids}, user_id="student")

    async def fake_cleanup(self, prefix):
        return {"prefix": prefix, "deleted": 0, "errors": []}

    monkeypatch.setattr(DeletionService, "_cleanup_job_storage", fake_cleanup)
    app.dependency_overrides[get_current_user] = lambda: {"id": "student"}
    app.dependency_overrides[get_db_pool] = lambda: pool
    try:
        response = TestClient(app).delete("/api/topics")
        assert response.status_code == 200
        assert response.json()["count"] == 2
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_retention_sweep_disabled_when_zero(monkeypatch):
    from app.tasks import pipeline as tasks
    monkeypatch.setattr(tasks, "get_settings", lambda: Settings(retention_days=0))
    result = await tasks.retention_sweep()
    assert result["disabled"] is True
    assert result["deleted"] == 0


@pytest.mark.asyncio
async def test_retention_sweep_deletes_old_terminal_jobs(monkeypatch):
    from app.tasks import pipeline as tasks

    class FakeConn:
        async def fetch(self, sql, *args):
            return [{"id": uuid4(), "user_id": "u1"}, {"id": uuid4(), "user_id": "u2"}]

        async def close(self):
            return None

    deleted_ids = []

    class FakeDeletion:
        async def delete_job(self, connection, job_id, user_id):
            deleted_ids.append(str(job_id))
            return {"deleted": True}

    monkeypatch.setattr(tasks, "get_settings", lambda: Settings(retention_days=30))

    async def fake_connect(*a, **k):
        return FakeConn()

    monkeypatch.setattr(tasks.asyncpg, "connect", fake_connect)
    monkeypatch.setattr(tasks, "DeletionService", lambda *a, **k: FakeDeletion())
    result = await tasks.retention_sweep()
    assert result["deleted"] == 2
    assert len(deleted_ids) == 2
