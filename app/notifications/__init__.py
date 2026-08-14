from functools import lru_cache

from app.core.config import settings
from app.notifications.base import NotificationSender
from app.notifications.console import ConsoleSender


@lru_cache
def get_sender() -> NotificationSender:
    if settings.notification_backend == "console":
        return ConsoleSender()
    raise ValueError(f"Unknown notification backend: {settings.notification_backend}")
