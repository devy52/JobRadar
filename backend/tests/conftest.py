"""Shared pytest fixtures for async SQLite database, FastAPI client, and local test users."""

from __future__ import annotations

from collections.abc import AsyncGenerator

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.models  # noqa: F401
from app.core.config import EnvSettings, Settings, get_settings, load_yaml_config
from app.core.db import Base, get_db
from app.core.security import CSRF_HEADER_NAME
from app.main import create_app


def make_test_settings(
    *,
    nvidia_key: str = "",
    gemini_key: str = "",
    openrouter_key: str = "",
    adzuna_app_id: str = "",
    adzuna_app_key: str = "",
    jooble_api_key: str = "",
    careerjet_affid: str = "",
    jsearch_api_key: str = "",
    serpapi_api_key: str = "",
    ats_boards: dict[str, list[str]] | None = None,
    india_rss_feeds: list[str] | None = None,
) -> Settings:
    """Construct isolated Settings for unit/API testing without touching .env."""
    yaml_cfg = load_yaml_config()
    if ats_boards is not None:
        yaml_cfg.providers.ats_boards = ats_boards
    if india_rss_feeds is not None:
        yaml_cfg.providers.india_rss_feeds = india_rss_feeds
    env_cfg = EnvSettings(
        _env_file=None,  # type: ignore[call-arg]
        app_secret_key="test-only-signing-key-32-bytes-minimum-1234",
        database_url="sqlite+aiosqlite:///:memory:",
        nvidia_api_key=nvidia_key,
        gemini_api_key=gemini_key,
        openrouter_api_key=openrouter_key,
        adzuna_app_id=adzuna_app_id,
        adzuna_app_key=adzuna_app_key,
        jooble_api_key=jooble_api_key,
        careerjet_affid=careerjet_affid,
        jsearch_api_key=jsearch_api_key,
        serpapi_api_key=serpapi_api_key,
    )
    return Settings(yaml=yaml_cfg, env=env_cfg)


@pytest.fixture()
async def test_app() -> AsyncGenerator[tuple[FastAPI, async_sessionmaker[AsyncSession], Settings]]:
    """Provision an isolated in-memory SQLite database and FastAPI app per test."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    settings = make_test_settings()
    app = create_app(settings)

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: settings

    try:
        yield app, session_factory, settings
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


async def sign_in_local_user(
    app: FastAPI,
    settings: Settings,
    *,
    email: str,
    name: str,
    password: str = "StrongPass123!",
) -> httpx.AsyncClient:
    """Register a local account via /api/v1/auth/register and return an authenticated client."""
    transport = httpx.ASGITransport(app=app)
    client = httpx.AsyncClient(transport=transport, base_url="http://testserver")
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "display_name": name, "password": password},
    )
    assert resp.status_code == 201, resp.text
    csrf_token = resp.cookies.get(settings.yaml.auth.csrf_cookie_name)
    assert csrf_token
    client.headers[CSRF_HEADER_NAME] = csrf_token
    return client
