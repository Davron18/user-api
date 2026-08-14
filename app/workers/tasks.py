import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.modules.users.models import User
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


async def _purge_unverified_users() -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(days=settings.unverified_user_ttl_days)

    async with AsyncSessionLocal() as session:
        stmt = delete(User).where(
            User.is_verified.is_(False),
            User.created_at < cutoff,
        )
        result = await session.execute(stmt)
        await session.commit()
        return result.rowcount


@celery_app.task(name="app.workers.tasks.purge_unverified_users")
def purge_unverified_users() -> int:
    deleted = asyncio.run(_purge_unverified_users())
    logger.info("Purged %s unverified users", deleted)
    return deleted