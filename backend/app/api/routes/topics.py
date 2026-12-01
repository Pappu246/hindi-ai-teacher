from typing import Any
from uuid import UUID

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, status

from app.api.dependencies import get_current_user
from app.core.database import get_db_pool
from app.schemas.topics import NotesResult, QuizResult, TopicCreate, TopicCreated, TopicStatus, VideoResult
from app.services.storage import create_signed_storage_url

router = APIRouter(prefix="/api/topics", tags=["topics"])


async def _owned_topic(pool: asyncpg.Pool, topic_id: UUID, user_id: str) -> asyncpg.Record:
    row = await pool.fetchrow(
        """
        SELECT id, user_id, topic, education_level, language_mode, status,
               error_message, created_at, updated_at, notes,
               revision_questions, video_path, subtitles_path, pdf_notes_path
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
    row = await pool.fetchrow(
        """
        INSERT INTO public.generation_jobs
            (user_id, topic, education_level, language_mode, status)
        VALUES ($1, $2, $3, $4, 'queued')
        RETURNING id, topic, education_level, language_mode, status, created_at
        """,
        user["id"],
        payload.topic.strip(),
        payload.education_level,
        payload.language_mode,
    )
    return dict(row)


@router.get("/{topic_id}/status", response_model=TopicStatus)
async def get_topic_status(
    topic_id: UUID,
    user: dict[str, Any] = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
) -> dict[str, Any]:
    row = await _owned_topic(pool, topic_id, user["id"])
    return {key: row[key] for key in (
        "id", "topic", "education_level", "language_mode", "status",
        "error_message", "created_at", "updated_at"
    )}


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
    video_url = await create_signed_storage_url(row["video_path"])
    return {
        "id": row["id"],
        "status": row["status"],
        "video_url": video_url,
        "subtitles_path": row["subtitles_path"],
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
    pdf_url = await create_signed_storage_url(row["pdf_notes_path"]) if row["pdf_notes_path"] else None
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
    if len(questions) != 3:
        raise HTTPException(status_code=status.HTTP_424_FAILED_DEPENDENCY, detail="Expected exactly three revision questions")
    return {"id": row["id"], "status": row["status"], "questions": questions}
