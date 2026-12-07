"""Async SQLAlchemy database engine, session factory, and portable column helpers.

Purpose: Provides async Postgres/Supabase connectivity and portable ORM types so tests
can run identically on SQLite (aiosqlite) while production runs on PostgreSQL 16.
Inputs: DATABASE_URL from EnvSettings.
Outputs: Base declarative class, AsyncSession dependency get_db, JSONType helper.
Architecture role: Persistence foundation for all JobRadar domain models.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from functools import lru_cache

from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings

# Portable JSON column: uses native JSONB on PostgreSQL and JSON on SQLite.
JSONType = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    """SQLAlchemy declarative base for all JobRadar ORM models."""


@lru_cache(maxsize=1)
def get_engine() -> AsyncEngine:
    """Create and cache the async SQLAlchemy engine from configured DATABASE_URL."""
    settings = get_settings()
    url = settings.env.database_url
    kwargs: dict[str, object] = {"echo": False, "future": True}
    if not url.startswith("sqlite"):
        kwargs["pool_size"] = settings.yaml.database.pool_size
        kwargs["pool_pre_ping"] = True
    return create_async_engine(url, **kwargs)


@lru_cache(maxsize=1)
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return cached async_sessionmaker bound to the application engine."""
    return async_sessionmaker(
        bind=get_engine(),
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an async database session."""
    factory = get_session_factory()
    async with factory() as session:
        yield session
