from collections.abc import AsyncIterator
from urllib.parse import quote_plus

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.core.enums import Role
from app.core.security import hash_password
from app.db.base import Base
from app.db.registry import Base as _registry_base  # noqa: F401  registers all models
from app.db.session import get_session
from app.main import app
from app.modules.users.models import User
from app.notifications import get_sender
from app.notifications.base import NotificationSender

TEST_DATABASE_URL = (
    f"postgresql+asyncpg://{settings.postgres_user}:"
    f"{quote_plus(settings.postgres_password.get_secret_value())}"
    f"@{settings.postgres_host}:{settings.postgres_port}/{settings.postgres_db}_test"
)


class FakeSender(NotificationSender):
    def __init__(self) -> None:
        self.messages: list[dict[str, str]] = []

    async def send(self, recipient: str, subject: str, body: str) -> None:
        self.messages.append({"recipient": recipient, "subject": subject, "body": body})

    @property
    def last_code(self) -> str:
        return self.messages[-1]["body"].split()[-1]


@pytest.fixture(scope="session")
async def engine():
    admin_url = TEST_DATABASE_URL.rsplit("/", 1)[0] + "/postgres"
    admin_engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
    async with admin_engine.connect() as conn:
        exists = await conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"),
            {"name": f"{settings.postgres_db}_test"},
        )
        if not exists:
            await conn.execute(text(f'CREATE DATABASE "{settings.postgres_db}_test"'))
    await admin_engine.dispose()

    engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
def session_maker(engine):
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture(autouse=True)
async def clean_tables(engine) -> AsyncIterator[None]:
    yield
    async with engine.begin() as conn:
        await conn.execute(
            text("TRUNCATE users, verification_codes, refresh_tokens CASCADE")
        )


@pytest.fixture
def sender() -> FakeSender:
    return FakeSender()


@pytest.fixture
async def client(session_maker, sender) -> AsyncIterator[AsyncClient]:
    async def override_get_session():
        async with session_maker() as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    app.dependency_overrides[get_sender] = lambda: sender

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as http_client:
        yield http_client

    app.dependency_overrides.clear()


@pytest.fixture
async def admin(session_maker) -> User:
    async with session_maker() as session:
        user = User(
            email="admin@example.com",
            hashed_password=hash_password("AdminPassw0rd!"),
            role=Role.ADMIN,
            is_verified=True,
        )
        session.add(user)
        await session.commit()
        return user

async def authenticate(client, email: str, password: str) -> dict[str, str]:
    response = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200, response.json()
    return {"Authorization": f"Bearer {response.json()['access_token']}"}