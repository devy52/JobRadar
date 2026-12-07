"""Provider registry mapping provider names to BaseJobProvider instances.

Purpose: Central lookup of all built-in India all-domain, global remote, ATS, and BYOK providers.
Inputs: Provider name string.
Outputs: BaseJobProvider instance or full provider catalog dictionary.
Architecture role: Used by ingestion, usage dashboard, and /api/v1/providers endpoints.
"""

from __future__ import annotations

from app.providers.adzuna import AdzunaProvider
from app.providers.ats_boards import AshbyProvider, GreenhouseProvider, LeverProvider
from app.providers.base import BaseJobProvider
from app.providers.byok_aggregators import JSearchProvider, SerpApiGoogleJobsProvider
from app.providers.careerjet import CareerjetProvider
from app.providers.india_rss import IndiaRssProvider
from app.providers.jooble import JoobleProvider
from app.providers.remote_feeds import ArbeitnowProvider, RemoteOkProvider, RemotiveProvider

_PROVIDERS: tuple[BaseJobProvider, ...] = (
    AdzunaProvider(),
    JoobleProvider(),
    CareerjetProvider(),
    IndiaRssProvider(),
    RemotiveProvider(),
    ArbeitnowProvider(),
    RemoteOkProvider(),
    GreenhouseProvider(),
    LeverProvider(),
    AshbyProvider(),
    JSearchProvider(),
    SerpApiGoogleJobsProvider(),
)

GLOBAL_REMOTE_TECH_PROVIDERS: frozenset[str] = frozenset(
    {"remotive", "arbeitnow", "remoteok"}
)

PROVIDER_REGISTRY: dict[str, BaseJobProvider] = {p.name: p for p in _PROVIDERS}


def get_all_providers() -> dict[str, BaseJobProvider]:
    """Return mapping of all registered JobRadar job providers."""
    return dict(PROVIDER_REGISTRY)


def get_provider(name: str) -> BaseJobProvider:
    """Resolve a provider by name, raising KeyError if unknown."""
    key = name.strip().lower()
    if key not in PROVIDER_REGISTRY:
        raise KeyError(f"Unknown job provider: {name}")
    return PROVIDER_REGISTRY[key]
