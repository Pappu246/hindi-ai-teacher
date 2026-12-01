import os

from celery import Celery

broker_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
celery_app = Celery(
    "hindi_ai_teacher",
    broker=broker_url,
    backend=broker_url,
    include=["app.tasks.video"],
)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_time_limit=1800,
    task_soft_time_limit=1500,
    broker_transport_options={"visibility_timeout": 3600},
)


@celery_app.task(name="hindi_ai_teacher.health_check")
def worker_health_check() -> str:
    return "worker-ready"
