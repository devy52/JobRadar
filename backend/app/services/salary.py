"""Adzuna-style salary estimation service with 7-day caching and deterministic fallback.

Purpose: Estimates min/median/max compensation for target roles in India and globally
using Adzuna's histogram endpoint within the 1,000 calls/month free tier, falling back
to disclosed salaries in canonical_jobs when Adzuna is capped or unconfigured.
Inputs: AsyncSession, Settings, role, country, location, optional user_id.
Outputs: SalaryEstimateResponse with source provenance and cache metadata.
Architecture role: Powers /api/v1/salary and job card salary estimate pills.
"""

from __future__ import annotations

import statistics
import uuid
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.job import CanonicalJob
from app.models.usage import SalaryEstimateCache
from app.providers.adzuna import ADZUNA_BASE_URL, COUNTRY_CURRENCY
from app.providers.base import DEFAULT_HTTP_TIMEOUT_SECONDS, DEFAULT_USER_AGENT
from app.schemas.providers import SalaryEstimateResponse
from app.services.usage import check_quota_allowance, log_provider_call


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize SQLite naive datetimes to UTC for safe comparison."""
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _compute_histogram_stats(
    histogram: dict[str, int | float],
) -> tuple[float | None, float | None, float | None, int]:
    """Compute weighted (min, median, max, sample_size) from Adzuna salary buckets."""
    buckets: list[tuple[float, int]] = []
    for raw_salary, raw_count in histogram.items():
        try:
            sal = float(raw_salary)
            cnt = int(raw_count)
        except (TypeError, ValueError):
            continue
        if cnt > 0:
            buckets.append((sal, cnt))

    if not buckets:
        return None, None, None, 0

    buckets.sort(key=lambda pair: pair[0])
    total = sum(cnt for _, cnt in buckets)
    sal_min = buckets[0][0]
    sal_max = buckets[-1][0]

    target_mid = total / 2.0
    running = 0
    sal_median = buckets[0][0]
    for sal, cnt in buckets:
        running += cnt
        if running >= target_mid:
            sal_median = sal
            break
    return sal_min, sal_median, sal_max, total


async def _fallback_from_canonical_jobs(
    db: AsyncSession,
    *,
    role: str,
    country: str,
    location: str,
) -> SalaryEstimateResponse:
    """Compute deterministic salary range from disclosed salaries in canonical_jobs."""
    country_upper = country.upper()
    default_currency = COUNTRY_CURRENCY.get(country.lower(), "USD")

    stmt = select(CanonicalJob).where(
        CanonicalJob.is_active.is_(True),
        (CanonicalJob.salary_min.is_not(None)) | (CanonicalJob.salary_max.is_not(None)),
    )
    if country_upper:
        stmt = stmt.where(CanonicalJob.country == country_upper)

    rows = (await db.execute(stmt)).scalars().all()
    role_tokens = [tok for tok in role.lower().split() if len(tok) >= 2]
    loc_lower = location.strip().lower()

    matched_midpoints: list[float] = []
    matched_mins: list[float] = []
    matched_maxs: list[float] = []
    currency = default_currency

    for job in rows:
        title_lower = job.normalized_title or job.title.lower()
        if role_tokens and not any(tok in title_lower for tok in role_tokens):
            continue
        if loc_lower and loc_lower not in job.location.lower() and loc_lower != job.city.lower():
            continue
        low = job.salary_min if job.salary_min is not None else job.salary_max
        high = job.salary_max if job.salary_max is not None else job.salary_min
        if low is None or high is None:
            continue
        matched_mins.append(low)
        matched_maxs.append(high)
        matched_midpoints.append((low + high) / 2.0)
        if job.salary_currency:
            currency = job.salary_currency

    if not matched_midpoints:
        return SalaryEstimateResponse(
            country=country.lower(),
            role=role,
            location=location,
            currency=default_currency,
            source="unavailable",
            cached=False,
            sample_size=0,
        )

    return SalaryEstimateResponse(
        country=country.lower(),
        role=role,
        location=location,
        currency=currency,
        salary_min=round(min(matched_mins), 2),
        salary_median=round(statistics.median(matched_midpoints), 2),
        salary_max=round(max(matched_maxs), 2),
        source="posting_range_fallback",
        cached=False,
        sample_size=len(matched_midpoints),
    )


async def get_salary_estimate(
    db: AsyncSession,
    settings: Settings,
    *,
    role: str,
    country: str = "in",
    location: str = "",
    user_id: uuid.UUID | None = None,
    client: httpx.AsyncClient | None = None,
) -> SalaryEstimateResponse:
    """Look up salary estimate via 7-day cache -> Adzuna histogram -> local posting fallback."""
    now = datetime.now(UTC)
    country_key = (country or "in").strip().lower()
    role_key = role.strip().lower()
    loc_key = location.strip().lower()
    currency = COUNTRY_CURRENCY.get(country_key, "USD")

    # 1. Check Postgres cache first
    cached_row = (
        await db.execute(
            select(SalaryEstimateCache)
            .where(
                SalaryEstimateCache.provider_name == "adzuna",
                SalaryEstimateCache.country == country_key,
                SalaryEstimateCache.role_key == role_key,
                SalaryEstimateCache.location_key == loc_key,
            )
            .order_by(SalaryEstimateCache.fetched_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    if cached_row is not None and _ensure_utc(cached_row.expires_at) > now:
        await log_provider_call(
            db,
            provider_name="adzuna",
            endpoint_kind="salary_histogram",
            status_code=200,
            cached=True,
            user_id=user_id,
        )
        await db.commit()
        raw_hist = cached_row.raw_payload.get("histogram")
        sample_size = (
            sum(int(v) for v in raw_hist.values() if isinstance(v, int | float))
            if isinstance(raw_hist, dict)
            else 0
        )
        return SalaryEstimateResponse(
            country=country_key,
            role=role,
            location=location,
            currency=cached_row.currency,
            salary_min=cached_row.salary_min,
            salary_median=cached_row.salary_median,
            salary_max=cached_row.salary_max,
            source="adzuna_cached",
            cached=True,
            sample_size=sample_size,
        )

    # 2. Check Adzuna configuration & monthly hard stop
    adzuna_configured = bool(
        settings.env.adzuna_app_id.strip() and settings.env.adzuna_app_key.strip()
    )
    allowed, _, _ = await check_quota_allowance(db, "adzuna", settings)
    if not adzuna_configured or not allowed:
        return await _fallback_from_canonical_jobs(
            db, role=role, country=country_key, location=location
        )

    # 3. Call Adzuna Histogram API
    url = f"{ADZUNA_BASE_URL}/{country_key}/histogram"
    params: dict[str, str] = {
        "app_id": settings.env.adzuna_app_id.strip(),
        "app_key": settings.env.adzuna_app_key.strip(),
        "what": role.strip(),
    }
    if location.strip():
        params["where"] = location.strip()

    owns_client = client is None
    http_client = client or httpx.AsyncClient(timeout=DEFAULT_HTTP_TIMEOUT_SECONDS)
    try:
        response = await http_client.get(
            url,
            params=params,
            headers={"User-Agent": DEFAULT_USER_AGENT},
        )
    except httpx.HTTPError as exc:
        await log_provider_call(
            db,
            provider_name="adzuna",
            endpoint_kind="salary_histogram",
            status_code=502,
            cached=False,
            user_id=user_id,
            error_detail=str(exc),
        )
        await db.commit()
        return await _fallback_from_canonical_jobs(
            db, role=role, country=country_key, location=location
        )
    finally:
        if owns_client:
            await http_client.aclose()

    if response.status_code >= 400:
        await log_provider_call(
            db,
            provider_name="adzuna",
            endpoint_kind="salary_histogram",
            status_code=response.status_code,
            cached=False,
            user_id=user_id,
            error_detail=f"Adzuna histogram HTTP {response.status_code}",
        )
        await db.commit()
        return await _fallback_from_canonical_jobs(
            db, role=role, country=country_key, location=location
        )

    payload = response.json()
    histogram = payload.get("histogram") or {}
    sal_min, sal_median, sal_max, sample_size = (
        _compute_histogram_stats(histogram)
        if isinstance(histogram, dict)
        else (None, None, None, 0)
    )

    await log_provider_call(
        db,
        provider_name="adzuna",
        endpoint_kind="salary_histogram",
        status_code=200,
        cached=False,
        user_id=user_id,
    )

    ttl_hours = settings.yaml.providers.adzuna.salary_cache_ttl_hours
    cache_entry = SalaryEstimateCache(
        provider_name="adzuna",
        country=country_key,
        role_key=role_key,
        location_key=loc_key,
        currency=currency,
        salary_min=sal_min,
        salary_median=sal_median,
        salary_max=sal_max,
        raw_payload=payload if isinstance(payload, dict) else {},
        fetched_at=now,
        expires_at=now + timedelta(hours=ttl_hours),
    )
    db.add(cache_entry)
    await db.commit()

    if sample_size == 0:
        return await _fallback_from_canonical_jobs(
            db, role=role, country=country_key, location=location
        )

    return SalaryEstimateResponse(
        country=country_key,
        role=role,
        location=location,
        currency=currency,
        salary_min=sal_min,
        salary_median=sal_median,
        salary_max=sal_max,
        source="adzuna_live",
        cached=False,
        sample_size=sample_size,
    )
