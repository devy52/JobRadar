"""Pydantic v2 schemas for SearchPresets, precision evaluation runs, and scrollable job feed.

Purpose: Defines filter customization models, evaluation run contracts, and paginated
job feed payloads with verdict counts and match/rejection explanations.
Inputs: API payloads for /api/v1/presets and /api/v1/jobs.
Outputs: Typed request/response schemas for Phase 3.
Architecture role: Validation boundary for search customization and precision matching.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class SearchPresetFilters(BaseModel):
    """Customizable hard filters and precision matching rules for a SearchPreset."""

    domains: list[str] = Field(default_factory=list)
    target_titles: list[str] = Field(default_factory=list)
    excluded_titles: list[str] = Field(default_factory=list)
    allowed_work_modes: list[str] = Field(default_factory=list)
    allowed_countries: list[str] = Field(default_factory=list)
    allowed_cities: list[str] = Field(default_factory=list)
    employment_types: list[str] = Field(default_factory=list)
    min_salary: float | None = Field(default=None, ge=0.0)
    salary_currency: str = "INR"
    undisclosed_salary_policy: Literal["allow", "penalize", "exclude"] = "allow"
    must_have_keywords: list[str] = Field(default_factory=list)
    nice_to_have_keywords: list[str] = Field(default_factory=list)
    excluded_keywords: list[str] = Field(default_factory=list)
    included_companies: list[str] = Field(default_factory=list)
    excluded_companies: list[str] = Field(default_factory=list)
    include_global_remote_feeds: bool = True
    allowed_providers: list[str] = Field(default_factory=list)
    excluded_providers: list[str] = Field(default_factory=list)
    direct_only: bool = False
    freshness_days: int = Field(default=30, ge=1, le=180)
    strong_match_threshold: int = Field(default=80, ge=50, le=100)
    use_llm_judge: bool = True
    block_high_risk_scams: bool = True
    min_trust_score: float | None = Field(default=50.0, ge=0.0, le=100.0)


class SearchPresetCreate(BaseModel):
    """Payload for creating a saved search customization preset."""

    name: str = Field(min_length=1, max_length=200)
    filters: SearchPresetFilters = Field(default_factory=SearchPresetFilters)
    is_default: bool = False


class SearchPresetUpdate(BaseModel):
    """Payload for updating an existing search customization preset."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    filters: SearchPresetFilters | None = None
    is_default: bool | None = None


class SearchPresetResponse(BaseModel):
    """Persisted SearchPreset returned to the authenticated owner."""

    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    filters: SearchPresetFilters
    is_default: bool
    created_at: datetime
    updated_at: datetime


class SearchPresetListResponse(BaseModel):
    """List of SearchPresets owned by the authenticated user."""

    items: list[SearchPresetResponse]


class EvaluateRunRequest(BaseModel):
    """Trigger precision evaluation of ingested jobs against a preset and resume."""

    preset_id: uuid.UUID
    resume_id: uuid.UUID | None = None
    max_llm_judgements: int = Field(default=25, ge=0, le=100)


class EvaluateRunResponse(BaseModel):
    """Summary counts emitted after evaluating jobs for a preset."""

    evaluated_count: int
    strong_match_count: int
    stretch_count: int
    reject_count: int
    llm_judged_count: int
    llm_providers_used: list[str]


class JobEvaluationSummary(BaseModel):
    """User-scoped match verdict, ATS score, evidence, and rejection breakdown."""

    id: uuid.UUID
    verdict: Literal["strong_match", "stretch", "reject"]
    gate_failed_at: str | None = None
    relevance_score: int
    ats_score: int
    matched_terms: list[str]
    missing_requirements: list[str]
    dealbreakers: list[str]
    evaluated_at: datetime


class JobFeedItem(BaseModel):
    """Canonical job card payload enriched with optional user evaluation."""

    id: uuid.UUID
    canonical_url: str
    source_urls: list[dict[str, str]]
    company: str
    title: str
    domain_category: str
    location: str
    country: str
    state_region: str
    city: str
    work_mode: str
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    employment_type: str
    seniority: str
    description_text: str
    is_agency: bool
    trust_score: float | None = None
    trust_flags: list[str]
    posted_at: datetime | None = None
    last_seen_at: datetime
    evaluation: JobEvaluationSummary | None = None


class VerdictCounts(BaseModel):
    """Tab badge counts for the scrollable job feed."""

    strong_match: int = 0
    stretch: int = 0
    reject: int = 0
    unevaluated: int = 0


class JobFeedResponse(BaseModel):
    """Paginated scrollable browse-and-decide job feed payload."""

    items: list[JobFeedItem]
    total: int
    page: int
    page_size: int
    has_more: bool
    counts_by_verdict: VerdictCounts


class TrustRescoreResponse(BaseModel):
    """Summary emitted after rescoring canonical jobs with the active BaseTrustScorer."""

    rescored_count: int
    high_risk_count: int
    scorer: str


class ScanJobsRequest(BaseModel):
    """One-click job scan payload combining provider ingestion and precision matching."""

    preset_id: uuid.UUID | None = None
    keywords: str = ""
    location: str = ""
    country: str = ""
    include_global_remote_feeds: bool | None = None
    max_llm_judgements: int = Field(default=25, ge=0, le=100)


class ScanJobsResponse(BaseModel):
    """Combined ingestion and evaluation telemetry returned by POST /api/v1/jobs/scan."""

    preset_id: uuid.UUID | None = None
    fetched_count: int
    inserted_count: int
    deduplicated_count: int
    evaluated_count: int
    strong_match_count: int
    stretch_count: int
    reject_count: int
    configured_providers_used: list[str]
    message: str
