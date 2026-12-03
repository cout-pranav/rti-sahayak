"""Async SQLAlchemy 2.0 engine and session management.

Supports local ``sqlite+aiosqlite`` (with WAL mode and foreign-key pragmas)
and remote Turso ``libSQL`` via ``DATABASE_URL``.
"""

from collections.abc import AsyncGenerator
from typing import Any

from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def _attach_sqlite_pragmas(engine: AsyncEngine) -> None:
    """Enable WAL mode, foreign keys, and busy timeout on SQLite connections."""

    @event.listens_for(engine.sync_engine, "connect")
    def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()


def build_engine(
    database_url: str | None = None,
    auth_token: str | None = None,
) -> AsyncEngine:
    """Create an async SQLAlchemy engine for local SQLite or Turso libSQL."""
    settings = get_settings()
    url = database_url or settings.database_url
    token = auth_token if auth_token is not None else settings.database_auth_token

    if url.startswith("sqlite+aiosqlite"):
        async_engine = create_async_engine(url, echo=settings.debug)
        _attach_sqlite_pragmas(async_engine)
        return async_engine

    # Turso / libSQL remote connection
    normalized_url = url.replace("libsql://", "sqlite+libsql://", 1) if url.startswith("libsql://") else url
    connect_args: dict[str, Any] = {}
    if token:
        connect_args["auth_token"] = token
    return create_async_engine(normalized_url, echo=settings.debug, connect_args=connect_args)


engine: AsyncEngine = build_engine()

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency that yields an async database session."""
    async with AsyncSessionLocal() as session:
        yield session
