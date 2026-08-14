from celery import Celery

from app.core.config import settings

celery_app = Celery("users_api", broker=settings.redis_url, backend=settings.redis_url)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    beat_schedule={
        "purge-unverified-users": {
            "task": "app.workers.tasks.purge_unverified_users",
            # Hourly is precise enough for a two-day deadline and keeps the
            # load negligible; a shorter interval would add nothing.
            "schedule": 3600.0,
        }
    },
)

celery_app.autodiscover_tasks(["app.workers"])