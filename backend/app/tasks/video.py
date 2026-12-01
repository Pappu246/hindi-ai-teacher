"""Celery background task for video assembly."""
import asyncio
import logging
from typing import Any

import httpx

from app.services.video import VideoAssemblyService
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, name="hindi_ai_teacher.assemble_video", track_started=True, max_retries=2, default_retry_delay=30)
def assemble_video_task(
    self: Any,
    generation_job_id: str,
    script: dict[str, Any],
    audio_assets: list[dict[str, Any]],
    background_music_path: str | None = None,
) -> dict[str, Any]:
    """Queue-safe entry point; Celery worker runs the async render pipeline."""
    self.update_state(state="PROGRESS", meta={"stage": "rendering"})
    try:
        return asyncio.run(VideoAssemblyService().assemble_and_store(
            generation_job_id, script, audio_assets,
            background_music_path=background_music_path,
        ))
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code not in {408, 429} and exc.response.status_code < 500:
            logger.exception("Non-retryable provider/storage response for %s", generation_job_id)
            raise
        logger.exception("Transient HTTP response during video assembly for %s", generation_job_id)
        raise self.retry(exc=exc) from exc
    except (httpx.TransportError, TimeoutError) as exc:
        logger.exception("Transient network error during video assembly for %s", generation_job_id)
        raise self.retry(exc=exc) from exc
    except Exception:
        logger.exception("Non-retryable video assembly failure for %s", generation_job_id)
        raise


def enqueue_video_assembly(
    generation_job_id: str,
    script: dict[str, Any],
    audio_assets: list[dict[str, Any]],
    background_music_path: str | None = None,
) -> str:
    """Publish a render request to Redis/Celery and return the task ID."""
    result = assemble_video_task.delay(generation_job_id, script, audio_assets, background_music_path)
    return result.id
