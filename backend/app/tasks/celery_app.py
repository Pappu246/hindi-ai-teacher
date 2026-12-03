import os

from celery import Celery

broker_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
celery_app = Celery(
    "hindi_ai_teacher",
    broker=broker_url,
    backend=broker_url,
    include=["app.tasks.video", "app.tasks.pipeline"],
)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_publish_retry=False,
    broker_connection_timeout=3,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    worker_cancel_long_running_tasks_on_connection_loss=True,
    beat_schedule={
        "recover-queued-jobs": {"task": "hindi_ai_teacher.dispatch", "schedule": 30.0},
        "retention-sweep": {"task": "hindi_ai_teacher.retention_sweep", "schedule": 86400.0},
    },
    broker_transport_options={"visibility_timeout": 3600},
)


@celery_app.task(name="hindi_ai_teacher.health_check")
def worker_health_check() -> str:
    return "worker-ready"
