"""Provider API usage logging, monthly quota enforcement, and dashboard aggregation.

Purpose: Tracks live and cached provider calls in provider_usage_logs, enforces Adzuna's
1,000 calls/month hard-stop ceiling, and aggregates metrics for /api/v1/usage.
Inputs: Provider call telemetry, Database session, Settings.
Outputs: ProviderUsageLog rows, quota allowance checks, UsageDashboardResponse.
Architecture role: Implements docs/PROVIDERS.md quota governance.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.usage import ProviderUsageLog
from app.providers.registry import get_all_providers
from app.schemas.providers import ProviderUsageItem, UsageDashboardResponse


def _month_start_utc(now: datetime | None = None) -> datetime:
    """Return UTC start of the current calendar month."""
    ref = now or datetime.now(UTC)
    return datetime(ref.year, ref.month, 1, tzinfo=UTC)


def _day_start_utc(now: datetime | None = None) -> datetime:
    """Return UTC midnight of the current day."""
    ref = now or datetime.now(UTC)
    return datetime(ref.year, ref.month, ref.day, tzinfo=UTC)


async def log_provider_call(
    db: AsyncSession,
    *,
    provider_name: str,
    endpoint_kind: str,
    status_code: int,
    cached: bool,
    user_id: uuid.UUID | None = None,
    error_detail: str | None = None,
) -> None:
    """Persist an audit entry for a live or cached provider interaction."""
    entry = ProviderUsageLog(
        provider_name=provider_name,
        endpoint_kind=endpoint_kind,
        user_id=user_id,
        status_code=status_code,
        cached=cached,
        error_detail=error_detail[:512] if error_detail else None,
        called_at=datetime.now(UTC),
    )
    db.add(entry)
    await db.flush()


async def get_monthly_live_calls(
    db: AsyncSession,
    provider_name: str,
    now: datetime | None = None,
) -> int:
    """Count uncached live API calls made to a provider in the current UTC month."""
    month_start = _month_start_utc(now)
    stmt = select(func.count(ProviderUsageLog.id)).where(
        ProviderUsageLog.provider_name == provider_name,
        ProviderUsageLog.cached.is_(False),
        ProviderUsageLog.called_at >= month_start,
    )
    result = await db.execute(stmt)
    return int(result.scalar_one() or 0)


async def check_quota_allowance(
    db: AsyncSession,
    provider_name: str,
    settings: Settings,
) -> tuple[bool, int, int | None]:
    """Return (allowed, used_this_month, hard_stop_cap) for a provider."""
    if provider_name != "adzuna":
        used = await get_monthly_live_calls(db, provider_name)
        return True, used, None

    adzuna_cfg = settings.yaml.providers.adzuna
    hard_cap = int(adzuna_cfg.monthly_quota * (adzuna_cfg.hard_stop_pct / 100.0))
    used = await get_monthly_live_calls(db, "adzuna")
    return used < hard_cap, used, hard_cap


async def build_usage_dashboard(
    db: AsyncSession,
    settings: Settings,
) -> UsageDashboardResponse:
    """Aggregate daily/monthly usage, cache hit rates, and quota thresholds per provider."""
    now = datetime.now(UTC)
    month_start = _month_start_utc(now)
    day_start = _day_start_utc(now)
    providers = get_all_providers()

    items: list[ProviderUsageItem] = []
    for name, provider in providers.items():
        live_month = int(
            (
                await db.execute(
                    select(func.count(ProviderUsageLog.id)).where(
                        ProviderUsageLog.provider_name == name,
                        ProviderUsageLog.cached.is_(False),
                        ProviderUsageLog.called_at >= month_start,
                    )
                )
            ).scalar_one()
            or 0
        )
        live_today = int(
            (
                await db.execute(
                    select(func.count(ProviderUsageLog.id)).where(
                        ProviderUsageLog.provider_name == name,
                        ProviderUsageLog.cached.is_(False),
                        ProviderUsageLog.called_at >= day_start,
                    )
                )
            ).scalar_one()
            or 0
        )
        cached_month = int(
            (
                await db.execute(
                    select(func.count(ProviderUsageLog.id)).where(
                        ProviderUsageLog.provider_name == name,
                        ProviderUsageLog.cached.is_(True),
                        ProviderUsageLog.called_at >= month_start,
                    )
                )
            ).scalar_one()
            or 0
        )
        last_row = (
            await db.execute(
                select(ProviderUsageLog)
                .where(ProviderUsageLog.provider_name == name)
                .order_by(ProviderUsageLog.called_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()

        total_month = live_month + cached_month
        cache_hit_rate = round((cached_month / total_month) * 100.0, 1) if total_month else 0.0

        quota: int | None = provider.monthly_quota
        remaining: int | None = None
        soft_warn = False
        hard_stop = False
        if name == "adzuna":
            adz_cfg = settings.yaml.providers.adzuna
            quota = adz_cfg.monthly_quota
            remaining = max(0, quota - live_month)
            soft_warn = live_month >= int(quota * (adz_cfg.soft_warn_pct / 100.0))
            hard_stop = live_month >= int(quota * (adz_cfg.hard_stop_pct / 100.0))

        items.append(
            ProviderUsageItem(
                provider_name=name,
                display_name=provider.display_name,
                configured=provider.is_configured(settings),
                live_calls_today=live_today,
                live_calls_month=live_month,
                cached_hits_month=cached_month,
                cache_hit_rate_pct=cache_hit_rate,
                monthly_quota=quota,
                remaining_quota=remaining,
                soft_warn_reached=soft_warn,
                hard_stop_reached=hard_stop,
                last_status_code=last_row.status_code if last_row else None,
                last_error=last_row.error_detail if last_row else None,
                last_called_at=last_row.called_at if last_row else None,
            )
        )

    return UsageDashboardResponse(generated_at=now, items=items)
