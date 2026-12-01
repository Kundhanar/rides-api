"""Async database engine, session factory and the declarative base."""

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from app.config import settings


class Base(DeclarativeBase):
    pass


_pool_args = (
    {"poolclass": NullPool}
    if settings.db_null_pool
    else {"pool_size": 10, "max_overflow": 10, "pool_pre_ping": True}
)
engine = create_async_engine(settings.database_url, **_pool_args)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """One session per request. Anything not committed is rolled back on exit."""
    async with SessionLocal() as session:
        yield session
