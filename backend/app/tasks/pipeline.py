"""Durable queue recovery and session-locked pipeline execution."""
from __future__ import annotations
import asyncio
import json
import logging
from uuid import UUID
import asyncpg
import httpx
from app.core.config import get_settings
from app.core.database import db_ssl_mode
from app.services.deletion import DeletionService
from app.services.pipeline import Pipeline, Cancelled, NeedsReview
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


def decode(value):
    return json.loads(value) if isinstance(value, str) else value


class PostgresStore:
    def __init__(self, connection, job_id):
        self.db, self.job_id = connection, job_id

    async def check_cancelled(self):
        if await self.db.fetchval("SELECT cancel_requested FROM public.generation_jobs WHERE id=$1", self.job_id):
            raise Cancelled()

    async def get(self, key):
        return decode(await self.db.fetchval("SELECT result FROM public.pipeline_checkpoints WHERE generation_job_id=$1 AND checkpoint_key=$2", self.job_id, key))

    async def put(self, key, value):
        await self.check_cancelled()
        await self.db.execute("INSERT INTO public.pipeline_checkpoints(generation_job_id,checkpoint_key,result) VALUES($1,$2,$3::jsonb) ON CONFLICT DO NOTHING",
                              self.job_id, key, json.dumps(value, ensure_ascii=False))

    async def replace(self, key, value):
        # Pipeline execution holds the job's advisory lock. No deletion window:
        # retain the old checkpoint until the repaired artifact is durable.
        await self.check_cancelled()
        await self.db.execute("INSERT INTO public.pipeline_checkpoints(generation_job_id,checkpoint_key,result) VALUES($1,$2,$3::jsonb) ON CONFLICT (generation_job_id,checkpoint_key) DO UPDATE SET result=EXCLUDED.result",
                              self.job_id, key, json.dumps(value, ensure_ascii=False))

    async def progress(self, stage, details):
        await self.check_cancelled()
        if "plan" in details:
            await self.db.execute("UPDATE public.generation_jobs SET topic_plan=$2::jsonb WHERE id=$1", self.job_id, json.dumps(details["plan"], ensure_ascii=False))
        await self.db.execute("UPDATE public.generation_jobs SET status=$2, progress=progress || $3::jsonb, updated_at=now() WHERE id=$1 AND NOT cancel_requested",
                              self.job_id, stage, json.dumps(details, ensure_ascii=False))

    async def complete(self, result):
        await self.check_cancelled()
        delivered = await self.db.fetchval("""UPDATE public.generation_jobs SET status='completed', script=$2::jsonb,
            topic_plan=$3::jsonb, coverage_report=$4::jsonb, notes=$5, revision_questions=$6::jsonb,
            video_path=$7, subtitles_path=$8, subtitles_vtt_path=$9, pdf_notes_path=$10,
            duration_seconds=$11, progress=progress || '{"delivery_complete":true}'::jsonb,
            error_message=NULL, updated_at=now() WHERE id=$1 AND NOT cancel_requested RETURNING id""",
            self.job_id, json.dumps(result["script"], ensure_ascii=False), json.dumps(result["plan"], ensure_ascii=False),
            json.dumps(result["coverage"], ensure_ascii=False), result["notes"], json.dumps(result["revision_questions"], ensure_ascii=False),
            result["video_path"], result["subtitles_path"], result["subtitles_vtt_path"], result["pdf_notes_path"], result["duration_seconds"])
        if not delivered:
            raise Cancelled()


async def execute(job_id: str):
    connection = await asyncpg.connect(get_settings().supabase_db_url, ssl=db_ssl_mode())
    identifier = UUID(job_id)
    try:
        # Session lock survives transactions, but is released automatically on worker crash.
        locked = await connection.fetchval("SELECT pg_try_advisory_lock(hashtextextended($1, 0))", str(identifier))
        if not locked:
            return {"status": "already_running"}
        job = await connection.fetchrow("SELECT * FROM public.generation_jobs WHERE id=$1", identifier)
        if not job or job["status"] in {"completed", "cancelled", "needs_review", "failed"}:
            return {"status": job["status"] if job else "missing"}
        store = PostgresStore(connection, identifier)
        try:
            return await Pipeline(store).run(dict(job))
        except Cancelled:
            await connection.execute("UPDATE public.generation_jobs SET status='cancelled', updated_at=now() WHERE id=$1", identifier)
            return {"status": "cancelled"}
        except NeedsReview:
            await connection.execute("UPDATE public.generation_jobs SET status='needs_review', error_message='Coverage or evidence requires correction. Check progress and resume after review.', updated_at=now() WHERE id=$1", identifier)
            return {"status": "needs_review"}
        except Exception:
            await connection.execute("UPDATE public.generation_jobs SET status='retrying', error_message='Processing interrupted; checkpoints retained.', updated_at=now() WHERE id=$1", identifier)
            raise
    finally:
        await connection.close()


def is_transient_error(error: Exception) -> bool:
    """Inspect the explicit cause chain, retaining HTTPX's mapped error type.

    HTTPX wraps HTTPCore exceptions; inspecting only the deepest cause loses
    the public TransportError. A concrete HTTP response is authoritative, and
    implicit context is deliberately not followed (it may be an earlier error).
    """
    seen = set()
    transient = False
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        if isinstance(error, httpx.HTTPStatusError):
            return error.response.status_code in {408, 429} or 500 <= error.response.status_code < 600
        transient = transient or isinstance(error, (httpx.TransportError, TimeoutError, asyncpg.PostgresConnectionError))
        error = error.__cause__
    return transient


@celery_app.task(bind=True, name="hindi_ai_teacher.generate_topic", max_retries=3, acks_late=True)
def generate_topic(self, job_id: str):
    try:
        # The Celery result backend only needs a small delivery summary.
        result = asyncio.run(execute(job_id))
        return {"status": result["status"], "generation_job_id": job_id}
    except Exception as exc:
        logger.exception("Pipeline interrupted for %s", job_id)
        if self.request.retries < self.max_retries and is_transient_error(exc):
            raise self.retry(exc=exc, countdown=30 * 2 ** self.request.retries)
        asyncio.run(mark_failed(job_id))
        raise


async def mark_failed(job_id):
    connection = await asyncpg.connect(get_settings().supabase_db_url, ssl=db_ssl_mode())
    try:
        await connection.execute("UPDATE public.generation_jobs SET status='failed', error_message='Processing failed. Correct configuration or provider issue and resume; checkpoints retained.', updated_at=now() WHERE id=$1 AND status='retrying'", UUID(job_id))
    finally:
        await connection.close()


async def queued_jobs():
    connection = await asyncpg.connect(get_settings().supabase_db_url, ssl=db_ssl_mode())
    try:
        return await connection.fetch("""SELECT id FROM public.generation_jobs WHERE status='queued' OR
            (status IN ('planning','researching','drafting','verifying','tts','rendering','validating','retrying')
             AND updated_at < now()-interval '5 minutes') ORDER BY updated_at LIMIT 100""")
    finally:
        await connection.close()


@celery_app.task(name="hindi_ai_teacher.dispatch")
def dispatch():
    # Duplicate messages are harmless: session lock and checkpoints fence execution.
    rows = asyncio.run(queued_jobs())
    for row in rows:
        generate_topic.delay(str(row["id"]))
    return len(rows)


async def retention_sweep():
    """Delete terminal jobs older than the configured retention window."""
    days = get_settings().retention_days
    if days <= 0:
        return {"retention_days": 0, "deleted": 0, "disabled": True}
    connection = await asyncpg.connect(get_settings().supabase_db_url, ssl=db_ssl_mode())
    try:
        rows = await connection.fetch(
            """SELECT id, user_id FROM public.generation_jobs
               WHERE status IN ('completed','failed','cancelled')
                 AND updated_at < now() - make_interval(secs => $1 * 86400)""",
            days,
        )
        deletion = DeletionService()
        deleted = 0
        for row in rows:
            result = await deletion.delete_job(connection, row["id"], str(row["user_id"]))
            if result.get("deleted"):
                deleted += 1
        return {"retention_days": days, "deleted": deleted}
    finally:
        await connection.close()


@celery_app.task(name="hindi_ai_teacher.retention_sweep")
def run_retention_sweep():
    return asyncio.run(retention_sweep())
