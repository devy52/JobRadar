"""Base provider contract and canonical draft models for JobRadar ingestion.

Purpose: Defines BaseJobProvider interface, ProviderQuery, RawJobPayload, and CanonicalJobDraft
so all India all-domain, global remote, ATS, and BYOK providers share a single pipeline.
Inputs: Search parameters (keywords, location, country, page) and Settings.
Outputs: RawJobPayload list and normalized CanonicalJobDraft objects.
Architecture role: Pluggable ingestion contract documented in docs/PROVIDERS.md.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.core.config import Settings

DEFAULT_USER_AGENT = "JobRadar/0.1 (+https://github.com/jobradar)"
DEFAULT_HTTP_TIMEOUT_SECONDS = 15.0


class ProviderQuery(BaseModel):
    """Normalized query sent to one or more job providers."""

    keywords: str = ""
    location: str = ""
    country: str = "in"
    page: int = Field(default=1, ge=1, le=20)
    results_per_page: int = Field(default=20, ge=1, le=50)
    rss_urls: list[str] = Field(default_factory=list)


class RawJobPayload(BaseModel):
    """Unprocessed external job record retained for raw audit and normalization."""

    provider_name: str
    external_id: str
    source_url: str
    payload: dict[str, Any]


class CanonicalJobDraft(BaseModel):
    """Normalized job posting ready for trust scoring and deduplicated persistence."""

    provider_name: str
    external_id: str
    dedup_fingerprint: str
    canonical_url: str
    source_url: str
    company: str
    title: str
    normalized_title: str
    domain_category: str
    location: str
    country: str
    state_region: str
    city: str
    work_mode: str
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    employment_type: str = "full_time"
    seniority: str = "unspecified"
    description_text: str
    is_agency: bool = False
    posted_at: datetime | None = None


class ProviderFetchError(RuntimeError):
    """Raised when a provider encounters an HTTP or payload error."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


class BaseJobProvider(ABC):
    """Abstract base class implemented by all JobRadar job data providers."""

    name: str = "base"
    display_name: str = "Base Provider"
    coverage: str = "Global"
    domains: str = "All"
    requires_api_key: bool = False
    monthly_quota: int | None = None

    @abstractmethod
    def is_configured(self, settings: Settings) -> bool:
        """Return True when required credentials or feed configurations are available."""

    @abstractmethod
    async def fetch_jobs(
        self,
        query: ProviderQuery,
        client: httpx.AsyncClient,
        settings: Settings,
    ) -> list[RawJobPayload]:
        """Fetch raw job records from the external provider."""

    @abstractmethod
    def normalize(self, raw: RawJobPayload) -> CanonicalJobDraft:
        """Convert a RawJobPayload into a CanonicalJobDraft."""
