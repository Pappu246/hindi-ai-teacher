"""Authoritative student data deletion.

Database rows are deleted first (FK ON DELETE CASCADE removes checkpoints,
citations, research sources and fact-check results). Storage cleanup runs
afterwards and is best-effort: a storage failure is recorded, never blocks
the authoritative deletion, and is surfaced in the response summary.
"""
from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

import asyncpg

from app.core.config import Settings, get_settings
from app.services.cleanup import StorageCleanupService

logger = logging.getLogger(__name__)


class DeletionService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.storage = StorageCleanupService(self.settings)

    async def _cleanup_job_storage(self, job_id: str) -> dict[str, Any]:
        try:
            return await self.storage.delete_prefix(f"{job_id}/")
        except Exception as exc:  # noqa: BLE001 - cleanup must never block deletion
            logger.warning("Storage cleanup failed for job %s: %s", job_id, exc)
            return {"prefix": f"{job_id}/", "deleted": 0, "errors": [f"cleanup failed: {exc}"]}

    async def delete_job(self, pool: asyncpg.Pool, job_id: UUID, user_id: str) -> dict[str, Any]:
        """Delete one owned job: DB row first, then best-effort storage cleanup."""
        job_id_str = str(job_id)
        async with pool.acquire() as connection:
            deleted = await connection.fetchval(
                "DELETE FROM public.generation_jobs WHERE id=$1 AND user_id=$2 RETURNING id",
                job_id,
                user_id,
            )
        if not deleted:
            return {"deleted": False, "reason": "not_found_or_not_owned", "storage": None}
        storage = await self._cleanup_job_storage(job_id_str)
        return {"deleted": True, "id": job_id_str, "storage": storage}

    async def delete_user_jobs(self, pool: asyncpg.Pool, user_id: str) -> dict[str, Any]:
        """Delete every job owned by a user (account-level purge)."""
        async with pool.acquire() as connection:
            rows = await connection.fetch(
                "SELECT id FROM public.generation_jobs WHERE user_id=$1", user_id
            )
            job_ids = [str(row["id"]) for row in rows]
            for job_id in job_ids:
                await connection.execute(
                    "DELETE FROM public.generation_jobs WHERE id=$1 AND user_id=$2",
                    UUID(job_id),
                    user_id,
                )
        storage_summaries = [await self._cleanup_job_storage(job_id) for job_id in job_ids]
        return {
            "deleted": True,
            "count": len(job_ids),
            "storage": storage_summaries,
        }
