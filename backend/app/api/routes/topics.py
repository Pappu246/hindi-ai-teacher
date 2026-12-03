from typing import Any
import json
import asyncio
import logging
from uuid import UUID

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, status

from app.api.dependencies import get_current_user
from app.core.database import get_db_pool
from app.schemas.topics import NotesResult, QuizResult, TopicCreate, TopicCreated, TopicList, TopicStatus, VideoResult
from app.services.deletion import DeletionService
from app.services.quotas import QuotaExceeded, QuotaService
from app.services.storage import create_signed_storage_url

router = APIRouter(prefix="/api/topics", tags=["topics"])


async def _owned_topic(pool: asyncpg.Pool, topic_id: UUID, user_id: str) -> asyncpg.Record:
    row = await pool.fetchrow(
        """
        SELECT id, user_id, topic, education_level, language_mode, status,
               error_message, created_at, updated_at, notes,
               revision_questions, video_path, subtitles_path, pdf_notes_path,
               progress, topic_plan, coverage_report, duration_seconds, subtitles_vtt_path, script
        FROM public.generation_jobs
        WHERE id = $1 AND user_id = $2
        """,
        topic_id,
        user_id,
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
    return row


@router.post("", response_model=TopicCreated, status_code=status.HTTP_202_ACCEPTED)
async def create_topic(
    payload: TopicCreate,
    user: dict[str, Any] = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
) -> dict[str, Any]:
    quotas = QuotaService()
    async with pool.acquire() as connection:
        async with connection.transaction():
            try:
                row = await quotas.check_and_reserve(
                    connection,
                    user["id"],
                    topic=payload.topic.strip(),
                    education_level=payload.education_level,
                    language_mode=payload.language_mode,
                    scope_context_json=json.dumps(payload.scope_context.model_dump(), ensure_ascii=False),
                )
            except QuotaExceeded as exc:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Generation quota exceeded: {exc}",
                ) from exc
    # DB row is a durable queue intent; beat recovers even if broker publish fails.
    try:
        from app.tasks.pipeline import generate_topic
        await asyncio.to_thread(generate_topic.delay, str(row["id"]))
    except Exception:
        logging.getLogger(__name__).exception("Queue publish delayed; dispatcher will recover job")
    return dict(row)


@router.get("", response_model=TopicList)
async def list_topics(
    user: dict[str, Any] = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
) -> dict[str, Any]:
    """List the current student's generation jobs, newest first."""
    rows = await pool.fetch(
        """
        SELECT id, topic, education_level, language_mode, status,
               created_at, updated_at, duration_seconds
        FROM public.generation_jobs
        WHERE user_id = $1
        ORDER BY created_at DESC
        LIMIT 100
        """,
        user["id"],
    )
    return {"topics": [dict(row) for row in rows]}


@router.get("/{topic_id}/status", response_model=TopicStatus)
async def get_topic_status(
    topic_id: UUID,
    user: dict[str, Any] = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
) -> dict[str, Any]:
    row = await _owned_topic(pool, topic_id, user["id"])
    result = {key: row[key] for key in (
        "id", "topic", "education_level", "language_mode", "status",
        "error_message", "created_at", "updated_at", "duration_seconds"
    )}
    for key in ("progress", "topic_plan", "coverage_report"):
        value = row[key]
        result[key] = json.loads(value) if isinstance(value, str) else value
    script = row["script"]
    script = json.loads(script) if isinstance(script, str) else script
    result["citations"] = (script or {}).get("citations", []) if row["status"] == "completed" else []
    return result


@router.get("/{topic_id}/video", response_model=VideoResult)
async def get_topic_video(
    topic_id: UUID,
    user: dict[str, Any] = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
) -> dict[str, Any]:
    row = await _owned_topic(pool, topic_id, user["id"])
    if row["status"] != "completed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Video is not ready yet")
    if not row["video_path"]:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video artifact not found")
    video_url = await create_signed_storage_url(row["video_path"], job_id=str(topic_id), kind="video")
    return {
        "id": row["id"],
        "status": row["status"],
        "video_url": video_url,
        "subtitles_path": row["subtitles_path"],
        "subtitles_url": await create_signed_storage_url(row["subtitles_vtt_path"], job_id=str(topic_id), kind="subtitles") if row["subtitles_vtt_path"] else None,
    }


@router.get("/{topic_id}/notes", response_model=NotesResult)
async def get_topic_notes(
    topic_id: UUID,
    user: dict[str, Any] = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
) -> dict[str, Any]:
    row = await _owned_topic(pool, topic_id, user["id"])
    if row["status"] != "completed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Notes are not ready yet")
    pdf_url = await create_signed_storage_url(row["pdf_notes_path"], job_id=str(topic_id), kind="notes") if row["pdf_notes_path"] else None
    if not row["notes"] and not pdf_url:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notes artifact not found")
    return {"id": row["id"], "status": row["status"], "notes": row["notes"], "pdf_notes_url": pdf_url}


@router.get("/{topic_id}/quiz", response_model=QuizResult)
async def get_topic_quiz(
    topic_id: UUID,
    user: dict[str, Any] = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
) -> dict[str, Any]:
    row = await _owned_topic(pool, topic_id, user["id"])
    if row["status"] != "completed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Revision questions are not ready yet")
    questions = row["revision_questions"] or []
    if isinstance(questions, str):
        questions = json.loads(questions)
    if len(questions) != 3:
        raise HTTPException(status_code=status.HTTP_424_FAILED_DEPENDENCY, detail="Expected exactly three revision questions")
    return {"id": row["id"], "status": row["status"], "questions": questions}


@router.post("/{topic_id}/cancel", status_code=202)
async def cancel_topic(topic_id: UUID, user: dict[str, Any] = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    await _owned_topic(pool, topic_id, user["id"])
    await pool.execute("UPDATE public.generation_jobs SET cancel_requested=true, status='cancelled', updated_at=now() WHERE id=$1 AND status <> 'completed'", topic_id)
    return {"id": topic_id, "cancellation_requested": True}


@router.post("/{topic_id}/resume", status_code=202)
async def resume_topic(topic_id: UUID, user: dict[str, Any] = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    row = await _owned_topic(pool, topic_id, user["id"])
    if row["status"] not in {"failed", "needs_review", "cancelled"}:
        raise HTTPException(status_code=409, detail="Only interrupted jobs can be resumed")
    async with pool.acquire() as connection:
        async with connection.transaction():
            # Same lock namespace as worker: do not race a still-finishing cancelled stage.
            if not await connection.fetchval("SELECT pg_try_advisory_xact_lock(hashtextextended($1,0))", str(topic_id)):
                raise HTTPException(status_code=409, detail="Worker is still stopping; retry resume shortly")
            if row["status"] == "needs_review":
                progress = row["progress"]
                progress = json.loads(progress) if isinstance(progress, str) else progress
                failed_id = progress.get("current_subtopic")
                if failed_id:
                    # Remove only failed subtopic generation/research, retaining valid sections.
                    for prefix in (f"v1/script/{failed_id}/", f"v1/research/{failed_id}/"):
                        await connection.execute("DELETE FROM public.pipeline_checkpoints WHERE generation_job_id=$1 AND starts_with(checkpoint_key,$2)", topic_id, prefix)
            await connection.execute("UPDATE public.generation_jobs SET status='queued', cancel_requested=false, error_message=NULL, updated_at=now() WHERE id=$1", topic_id)
    # The durable dispatcher will publish this queued job.
    return {"id": topic_id, "status": "queued"}


@router.delete("/{topic_id}", status_code=200)
async def delete_topic(
    topic_id: UUID,
    user: dict[str, Any] = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
) -> dict[str, Any]:
    """Delete one owned job and its artifacts. Storage cleanup is best-effort."""
    result = await DeletionService().delete_job(pool, topic_id, user["id"])
    if not result["deleted"]:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
    return result


@router.delete("", status_code=200)
async def delete_all_topics(
    user: dict[str, Any] = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
) -> dict[str, Any]:
    """Purge every generation job owned by the current student."""
    return await DeletionService().delete_user_jobs(pool, user["id"])
