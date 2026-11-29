"""Async SQLite database setup."""
from __future__ import annotations

from typing import AsyncGenerator
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from sonicforge.config import settings

engine = create_async_engine(
    settings.database_url,
    echo=settings.is_development,
    future=True,
)

async_session_maker = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""
    pass


async def init_db() -> None:
    """Create all tables on startup."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

        def ensure_project_columns(sync_conn) -> None:
            columns = {column["name"] for column in inspect(sync_conn).get_columns("projects")}
            if "master_volume" not in columns:
                sync_conn.exec_driver_sql(
                    "ALTER TABLE projects ADD COLUMN master_volume FLOAT DEFAULT 1.0"
                )

        await conn.run_sync(ensure_project_columns)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """Dependency: yield an async DB session."""
    async with async_session_maker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
