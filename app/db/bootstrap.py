import logging

from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.enums import Role
from app.core.security import hash_password
from app.db.session import AsyncSessionLocal
from app.modules.users.models import User
from app.modules.users.repository import UserRepository

logger = logging.getLogger(__name__)


async def create_first_admin() -> None:
    # Create an initial administrator if configured and not already present.
    if not settings.first_admin_email or not settings.first_admin_password:
        return

    async with AsyncSessionLocal() as session:
        repository = UserRepository(session)
        if await repository.get_by_email(settings.first_admin_email) is not None:
            return

        try:
            await repository.create(
                User(
                    email=settings.first_admin_email,
                    hashed_password=hash_password(
                        settings.first_admin_password.get_secret_value()
                    ),
                    role=Role.ADMIN,
                    is_verified=True,
                )
            )
            await session.commit()
        except IntegrityError:
            # Another worker process created the admin between the check above
            # and this insert. The unique index is the real guard here.
            await session.rollback()
            return

        logger.info("Created first admin: %s", settings.first_admin_email)