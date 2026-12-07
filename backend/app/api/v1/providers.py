"""Job provider catalog and multi-provider ingestion trigger endpoints.

Purpose: Exposes registered India all-domain, global remote, ATS, and BYOK providers
plus an authenticated ingestion endpoint for refreshing canonical_jobs.
Inputs: Authenticated User, Settings, IngestRequest payloads.
Outputs: ProviderListResponse and IngestionRunResponse.
Architecture role: /api/v1/providers resource endpoints.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.security import get_current_user
from app.models.preset import SearchPreset
from app.models.user import User
from app.providers.base import ProviderQuery
from app.providers.registry import get_all_providers
from app.schemas.matching import SearchPresetFilters
from app.schemas.providers import (
    IngestionRunResponse,
    IngestRequest,
    ProviderListResponse,
    ProviderStatusItem,
)
from app.services.ingestion import ingest_jobs

router = APIRouter(prefix="/providers", tags=["providers"])


@router.get("", response_model=ProviderListResponse)
async def list_providers(
    _current_user: Annotated[User, Depends(get_current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProviderListResponse:
    """List all registered providers and whether each has required keys/feeds configured."""
    items = [
        ProviderStatusItem(
            name=provider.name,
            display_name=provider.display_name,
            coverage=provider.coverage,
            domains=provider.domains,
            requires_api_key=provider.requires_api_key,
            configured=provider.is_configured(settings),
            monthly_quota=provider.monthly_quota,
        )
        for provider in get_all_providers().values()
    ]
    return ProviderListResponse(items=items)


@router.post("/ingest", response_model=IngestionRunResponse)
async def trigger_ingestion(
    payload: IngestRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> IngestionRunResponse:
    """Fetch, normalize, and deduplicate jobs across requested or configured providers."""
    include_global_remote = payload.include_global_remote_feeds
    provider_names = payload.providers
    excluded_providers: list[str] = []

    if payload.preset_id is not None:
        preset = (
            await db.execute(
                select(SearchPreset).where(
                    SearchPreset.id == payload.preset_id,
                    SearchPreset.user_id == current_user.id,
                )
            )
        ).scalar_one_or_none()
        if preset is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Search preset not found.",
            )
        preset_filters = SearchPresetFilters.model_validate(preset.filters_json or {})
        include_global_remote = (
            include_global_remote and preset_filters.include_global_remote_feeds
        )
        if provider_names is None and preset_filters.allowed_providers:
            provider_names = preset_filters.allowed_providers
        excluded_providers = list(preset_filters.excluded_providers)

    query = ProviderQuery(
        keywords=payload.keywords,
        location=payload.location,
        country=payload.country,
        page=payload.page,
        results_per_page=payload.results_per_page,
        rss_urls=payload.rss_urls,
    )
    return await ingest_jobs(
        db=db,
        settings=settings,
        query=query,
        provider_names=provider_names,
        include_global_remote_feeds=include_global_remote,
        excluded_providers=excluded_providers,
        user_id=current_user.id,
    )
