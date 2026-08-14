import logging

from app.notifications.base import NotificationSender

logger = logging.getLogger(__name__)


class ConsoleSender(NotificationSender):
    async def send(self, recipient: str, subject: str, body: str) -> None:
        logger.info("[notification] to=%s subject=%s body=%s", recipient, subject, body)
