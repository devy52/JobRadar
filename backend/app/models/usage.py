"""ProviderUsageLog and SalaryEstimateCache ORM models for quota governance.

Purpose: Tracks external API calls (Adzuna 1,000/mo free tier, Jooble, etc.) and caches
salary estimates across users to minimize external quota consumption.
Inputs: Provider HTTP telemetry and normalized salary lookup responses.
Outputs: Usage dashboard metrics and TTL-cached salary estimate rows.
Architecture role: Enforces PROVIDERS.md quota caps and powers /usage dashboard.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, JSONType


def _utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class ProviderUsageLog(Base):
    """Audit record of every live or cached provider lookup for quota enforcement."""

    __tablename__ = "provider_usage_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    provider_name: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    endpoint_kind: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    status_code: Mapped[int] = mapped_column(Integer, default=200, nullable=False)
    cached: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    error_detail: Mapped[str | None] = mapped_column(String(512), nullable=True)
    called_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, index=True, nullable=False
    )


class SalaryEstimateCache(Base):
    """TTL-cached Adzuna or fallback salary estimate keyed by country, role, and location."""

    __tablename__ = "salary_estimates_cache"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    provider_name: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    country: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    role_key: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    location_key: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    currency: Mapped[str] = mapped_column(String(16), nullable=False)
    salary_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    salary_median: Mapped[float | None] = mapped_column(Float, nullable=True)
    salary_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    raw_payload: Mapped[dict[str, object]] = mapped_column(JSONType, default=dict, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False
    )
