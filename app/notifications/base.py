from abc import ABC, abstractmethod


class NotificationSender(ABC):
    @abstractmethod
    async def send(self, recipient: str, subject: str, body: str) -> None:
        """Deliver a message to a single recipient."""
