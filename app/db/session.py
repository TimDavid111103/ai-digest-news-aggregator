from __future__ import annotations

import os
from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.models import Base  # noqa: F401 — imported so Alembic can find metadata

_DATABASE_URL = os.environ.get("DATABASE_URL")

if _DATABASE_URL:
    engine = create_async_engine(_DATABASE_URL, echo=False, pool_pre_ping=True)
    AsyncSessionLocal: async_sessionmaker | None = async_sessionmaker(
        engine, expire_on_commit=False
    )
else:
    engine = None
    AsyncSessionLocal = None


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    if AsyncSessionLocal is None:
        raise RuntimeError("DATABASE_URL is not set")
    async with AsyncSessionLocal() as session:
        yield session
