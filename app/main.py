import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.router import api_router
from app.core.config import settings
from app.core.exceptions import AppError, app_error_handler
from app.db.bootstrap import create_first_admin
from app.db.session import engine, get_session

logger = logging.getLogger("app")
logger.setLevel(logging.INFO)
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    )
    logger.addHandler(handler)

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    await create_first_admin()
    yield
    await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="User management API: registration, authentication, verification and roles.",
    lifespan=lifespan,
    docs_url="/docs",
    openapi_url="/openapi.json",
)

app.add_exception_handler(AppError, app_error_handler)

app.include_router(api_router)


@app.get("/health", tags=["system"], summary="Health check")
async def health(session: Annotated[AsyncSession, Depends(get_session)],) -> dict[str, str]:
    await session.execute(text("SELECT 1"))
    return {"status": "ok"}

