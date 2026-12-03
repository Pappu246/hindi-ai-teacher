"""Per-user usage quotas with a transaction-level advisory lock.

Enforced before a generation job is inserted, inside the same transaction that
performs the INSERT, so concurrent requests for one user cannot race the check.
Terminal statuses never count against the active cap; the daily window is a
rolling 24h budget. Limits come from settings and default conservatively.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import asyncpg

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

# Job statuses that still consume a generation slot.
ACTIVE_JOB_STATUSES = (
    "queued", "planning", "researching", "drafting", "verifying",
    "tts", "rendering", "validating", "retrying",
)


class QuotaExceeded(Exception):
    """Raised when a user would exceed an allowed generation budget."""

    def __init__(self, limit_name: str, limit: int, used: int) -> None:
        self.limit_name = limit_name
        self.limit = limit
        self.used = used
        super().__init__(f"{limit_name} quota exceeded ({used}/{limit})")


class QuotaService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def check_and_reserve(
        self,
        connection: asyncpg.Connection,
        user_id: str,
        *,
        topic: str,
        education_level: str,
        language_mode: str,
        scope_context_json: str,
    ) -> asyncpg.Record:
        """Check quotas and INSERT the queued job under the user's advisory lock.

        The caller must pass a connection inside an open transaction. The
        blocking xact-scoped advisory lock serializes check+insert for this
        user: a concurrent request waits for the current transaction to commit
        and then re-checks the counts, so two requests cannot both pass the
        count check before inserting.
        """
        await connection.fetchval(
            "SELECT pg_advisory_xact_lock(hashtextextended($1, 0))", user_id
        )

        active = await connection.fetchval(
            "SELECT count(*)::int FROM public.generation_jobs "
            "WHERE user_id=$1 AND status = ANY($2::text[])",
            user_id,
            list(ACTIVE_JOB_STATUSES),
        )
        if active >= self.settings.quota_max_active_jobs:
            raise QuotaExceeded("active_jobs", self.settings.quota_max_active_jobs, active)

        daily_since = datetime.now(timezone.utc) - __import__("datetime").timedelta(hours=24)
        daily = await connection.fetchval(
            "SELECT count(*)::int FROM public.generation_jobs "
            "WHERE user_id=$1 AND created_at >= $2",
            user_id,
            daily_since,
        )
        if daily >= self.settings.quota_daily_jobs:
            raise QuotaExceeded("daily_jobs", self.settings.quota_daily_jobs, daily)

        return await connection.fetchrow(
            """
            INSERT INTO public.generation_jobs
                (user_id, topic, education_level, language_mode, scope_context, status)
            VALUES ($1, $2, $3, $4, $5::jsonb, 'queued')
            RETURNING id, topic, education_level, language_mode, status, created_at
            """,
            user_id,
            topic,
            education_level,
            language_mode,
            scope_context_json,
        )
