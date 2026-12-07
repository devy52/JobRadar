"""Pydantic v2 schemas for providers, ingestion runs, Adzuna salary estimates, and usage.

Purpose: Defines typed API contracts for /api/v1/providers, /api/v1/salary, and /api/v1/usage.
Inputs: API query/body payloads and service outputs.
Outputs: Validated JSON response models.
Architecture role: Validation boundary for Phase 2 ingestion, salary, and quota endpoints.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ProviderStatusItem(BaseModel):
    """Configuration and quota metadata for a registered job provider."""

    name: str
    display_name: str
    coverage: str
    domains: str
    requires_api_key: bool
    configured: bool
    monthly_quota: int | None = None


class ProviderListResponse(BaseModel):
    """Catalog of all registered job providers."""

    items: list[ProviderStatusItem]


class IngestRequest(BaseModel):
    """Parameters for triggering multi-provider job ingestion."""

    keywords: str = ""
    location: str = ""
    country: str = "in"
    page: int = Field(default=1, ge=1, le=20)
    results_per_page: int = Field(default=20, ge=1, le=50)
    providers: list[str] | None = None
    rss_urls: list[str] = Field(default_factory=list)
    include_global_remote_feeds: bool = True
    preset_id: uuid.UUID | None = None


class ProviderRunResult(BaseModel):
    """Per-provider summary inside an ingestion run."""

    provider_name: str
    status: Literal["ok", "skipped_unconfigured", "quota_stopped", "error"]
    fetched_count: int = 0
    inserted_count: int = 0
    deduplicated_count: int = 0
    error_detail: str | None = None


class IngestionRunResponse(BaseModel):
    """Aggregate result of an ingestion run across requested providers."""

    total_fetched: int
    total_inserted: int
    total_deduplicated: int
    provider_results: list[ProviderRunResult]


class SalaryEstimateResponse(BaseModel):
    """Adzuna-style salary estimate with cache and fallback provenance."""

    country: str
    role: str
    location: str
    currency: str
    salary_min: float | None = None
    salary_median: float | None = None
    salary_max: float | None = None
    source: Literal["adzuna_live", "adzuna_cached", "posting_range_fallback", "unavailable"]
    cached: bool
    sample_size: int = 0


class ProviderUsageItem(BaseModel):
    """Per-provider quota, cache efficiency, and recent call status."""

    provider_name: str
    display_name: str
    configured: bool
    live_calls_today: int
    live_calls_month: int
    cached_hits_month: int
    cache_hit_rate_pct: float
    monthly_quota: int | None = None
    remaining_quota: int | None = None
    soft_warn_reached: bool = False
    hard_stop_reached: bool = False
    last_status_code: int | None = None
    last_error: str | None = None
    last_called_at: datetime | None = None


class UsageDashboardResponse(BaseModel):
    """Aggregate API usage and quota dashboard payload."""

    generated_at: datetime
    items: list[ProviderUsageItem]
