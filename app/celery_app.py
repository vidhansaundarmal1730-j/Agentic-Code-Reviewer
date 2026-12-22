from celery import Celery

from app.config import get_settings

settings = get_settings()

redis_url = (
    settings.redis_url.get_secret_value()
    if settings.redis_url is not None
    else None
)

celery_app = Celery(
    "agentic_code_reviewer",
    broker=redis_url,
    backend=redis_url,
    include=["app.tasks.review_tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    result_expires=3600,
    broker_connection_retry_on_startup=True,
)