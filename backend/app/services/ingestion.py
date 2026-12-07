"""Multi-provider job ingestion, trust hook execution, and cross-source deduplication.

Purpose: Orchestrates configured providers, enforces quota stops, logs usage, runs the
configured BaseTrustScorer (NoOpTrustScorer in Phase 1-4), and deduplicates jobs into
canonical_jobs by SHA-256 fingerprint.
Inputs: AsyncSession, Settings, ProviderQuery, optional provider list and httpx.AsyncClient.
Outputs: IngestionRunResponse summarizing fetched, inserted, and deduplicated job counts.
Architecture role: Core multi-provider ingestion pipeline feeding the scrollable job feed.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.job import CanonicalJob, RawJob
from app.providers.base import (
    DEFAULT_HTTP_TIMEOUT_SECONDS,
    CanonicalJobDraft,
    ProviderFetchError,
    ProviderQuery,
)
from app.providers.registry import GLOBAL_REMOTE_TECH_PROVIDERS, get_all_providers
from app.schemas.providers import IngestionRunResponse, ProviderRunResult
from app.services.trust import TrustJobInput, get_trust_scorer
from app.services.usage import check_quota_allowance, log_provider_call


async def _upsert_canonical_job(
    db: AsyncSession,
    draft: CanonicalJobDraft,
    *,
    trust_score: float | None,
    trust_flags: list[str],
) -> bool:
    """Insert a new CanonicalJob or merge source provenance into an existing duplicate.

    Returns True if a new CanonicalJob was inserted, False if merged into an existing row.
    """
    existing = (
        await db.execute(
            select(CanonicalJob).where(
                CanonicalJob.dedup_fingerprint == draft.dedup_fingerprint
            )
        )
    ).scalar_one_or_none()

    now = datetime.now(UTC)
    source_entry = {
        "provider": draft.provider_name,
        "url": draft.source_url or draft.canonical_url,
    }

    if existing is None:
        job = CanonicalJob(
            dedup_fingerprint=draft.dedup_fingerprint,
            canonical_url=draft.canonical_url or draft.source_url,
            source_urls=[source_entry],
            company=draft.company[:255],
            title=draft.title[:512],
            normalized_title=draft.normalized_title[:512],
            domain_category=draft.domain_category[:64],
            location=draft.location[:255],
            country=draft.country[:64],
            state_region=draft.state_region[:128],
            city=draft.city[:128],
            work_mode=draft.work_mode[:32],
            salary_min=draft.salary_min,
            salary_max=draft.salary_max,
            salary_currency=draft.salary_currency,
            employment_type=draft.employment_type[:64],
            seniority=draft.seniority[:64],
            description_text=draft.description_text,
            is_agency=draft.is_agency,
            is_active=True,
            trust_score=trust_score,
            trust_flags=trust_flags,
            posted_at=draft.posted_at,
            last_seen_at=now,
        )
        db.add(job)
        await db.flush()
        return True

    # Merge source provenance cleanly without duplicating identical (provider, url) pairs.
    merged_sources = list(existing.source_urls or [])
    if source_entry not in merged_sources:
        merged_sources.append(source_entry)
    existing.source_urls = merged_sources
    existing.last_seen_at = now
    existing.is_active = True
    if len(draft.description_text) > len(existing.description_text):
        existing.description_text = draft.description_text
    if existing.salary_min is None and draft.salary_min is not None:
        existing.salary_min = draft.salary_min
        existing.salary_max = draft.salary_max
        existing.salary_currency = draft.salary_currency
    if trust_score is not None:
        existing.trust_score = trust_score
        existing.trust_flags = trust_flags
    await db.flush()
    return False


async def ingest_jobs(
    db: AsyncSession,
    settings: Settings,
    query: ProviderQuery,
    *,
    provider_names: list[str] | None = None,
    include_global_remote_feeds: bool = True,
    excluded_providers: list[str] | None = None,
    user_id: uuid.UUID | None = None,
    client: httpx.AsyncClient | None = None,
) -> IngestionRunResponse:
    """Fetch, normalize, trust-score, and deduplicate jobs across selected providers."""
    all_providers = get_all_providers()
    raw_targets = provider_names or (
        settings.yaml.providers.enabled_by_default or list(all_providers.keys())
    )
    excluded_set = {p.strip().lower() for p in (excluded_providers or []) if p.strip()}
    if not include_global_remote_feeds:
        excluded_set |= set(GLOBAL_REMOTE_TECH_PROVIDERS)
    target_names = [p for p in raw_targets if p.strip().lower() not in excluded_set]
    trust_scorer = get_trust_scorer(settings.yaml.trust.scorer)

    results: list[ProviderRunResult] = []
    total_fetched = 0
    total_inserted = 0
    total_dedup = 0

    owns_client = client is None
    http_client = client or httpx.AsyncClient(timeout=DEFAULT_HTTP_TIMEOUT_SECONDS)

    try:
        for raw_name in target_names:
            name = raw_name.strip().lower()
            provider = all_providers.get(name)
            if provider is None:
                results.append(
                    ProviderRunResult(
                        provider_name=name,
                        status="error",
                        error_detail=f"Unknown provider '{name}'",
                    )
                )
                continue

            has_rss_override = name == "india_rss" and len(query.rss_urls) > 0
            if not provider.is_configured(settings) and not has_rss_override:
                results.append(
                    ProviderRunResult(provider_name=name, status="skipped_unconfigured")
                )
                continue

            allowed, used, cap = await check_quota_allowance(db, name, settings)
            if not allowed:
                results.append(
                    ProviderRunResult(
                        provider_name=name,
                        status="quota_stopped",
                        error_detail=f"Monthly quota safety stop reached ({used}/{cap}).",
                    )
                )
                continue

            try:
                raw_items = await provider.fetch_jobs(query, http_client, settings)
            except (ProviderFetchError, httpx.HTTPError) as exc:
                status_code = exc.status_code if isinstance(exc, ProviderFetchError) else 502
                await log_provider_call(
                    db,
                    provider_name=name,
                    endpoint_kind="search",
                    status_code=status_code,
                    cached=False,
                    user_id=user_id,
                    error_detail=str(exc),
                )
                results.append(
                    ProviderRunResult(
                        provider_name=name,
                        status="error",
                        error_detail=str(exc),
                    )
                )
                continue

            await log_provider_call(
                db,
                provider_name=name,
                endpoint_kind="search",
                status_code=200,
                cached=False,
                user_id=user_id,
            )

            inserted = 0
            deduplicated = 0
            for raw_item in raw_items:
                db.add(
                    RawJob(
                        provider_name=raw_item.provider_name,
                        external_id=raw_item.external_id[:255],
                        source_url=raw_item.source_url[:2048],
                        payload_json=raw_item.payload,
                    )
                )
                draft = provider.normalize(raw_item)
                trust = await trust_scorer.score(
                    TrustJobInput(
                        title=draft.title,
                        company=draft.company,
                        canonical_url=draft.canonical_url,
                        description_text=draft.description_text,
                        provider_name=draft.provider_name,
                        salary_min=draft.salary_min,
                        salary_max=draft.salary_max,
                        salary_currency=draft.salary_currency,
                    )
                )
                was_inserted = await _upsert_canonical_job(
                    db,
                    draft,
                    trust_score=trust.trust_score,
                    trust_flags=trust.flags,
                )
                if was_inserted:
                    inserted += 1
                else:
                    deduplicated += 1

            total_fetched += len(raw_items)
            total_inserted += inserted
            total_dedup += deduplicated
            results.append(
                ProviderRunResult(
                    provider_name=name,
                    status="ok",
                    fetched_count=len(raw_items),
                    inserted_count=inserted,
                    deduplicated_count=deduplicated,
                )
            )
        await db.commit()
    finally:
        if owns_client:
            await http_client.aclose()

    return IngestionRunResponse(
        total_fetched=total_fetched,
        total_inserted=total_inserted,
        total_deduplicated=total_dedup,
        provider_results=results,
    )
