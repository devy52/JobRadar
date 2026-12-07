"""RawJob, CanonicalJob, and user-scoped JobEvaluation ORM models.

Purpose: Models shared deduplicated job postings (including Build 2 trust_score hooks)
and per-user deterministic relevance + ATS evaluations.
Inputs: Normalized provider job payloads and deterministic evaluation verdicts.
Outputs: Shared canonical postings and isolated user_id job evaluations.
Architecture role: Core discovery, deduplication, trust-hook, and matching tables.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, JSONType


def _utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class RawJob(Base):
    """Unprocessed job payload captured from an external provider for audit and replay."""

    __tablename__ = "raw_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    provider_name: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    external_id: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    source_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    payload_json: Mapped[dict[str, object]] = mapped_column(JSONType, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )


class CanonicalJob(Base):
    """Deduplicated canonical job posting shared across local accounts."""

    __tablename__ = "canonical_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    dedup_fingerprint: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False
    )
    canonical_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    source_urls: Mapped[list[dict[str, str]]] = mapped_column(
        JSONType, default=list, nullable=False
    )
    company: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(512), index=True, nullable=False)
    normalized_title: Mapped[str] = mapped_column(String(512), index=True, nullable=False)
    domain_category: Mapped[str] = mapped_column(
        String(64), index=True, default="general", nullable=False
    )
    location: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    country: Mapped[str] = mapped_column(String(64), index=True, default="", nullable=False)
    state_region: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    city: Mapped[str] = mapped_column(String(128), index=True, default="", nullable=False)
    work_mode: Mapped[str] = mapped_column(
        String(32), index=True, default="unspecified", nullable=False
    )
    salary_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    salary_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    salary_currency: Mapped[str | None] = mapped_column(String(16), nullable=True)
    employment_type: Mapped[str] = mapped_column(String(64), default="full_time", nullable=False)
    seniority: Mapped[str] = mapped_column(String(64), default="unspecified", nullable=False)
    description_text: Mapped[str] = mapped_column(Text, nullable=False)
    is_agency: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    # Build 2 trust hooks (nullable in Build 1 with NoOpTrustScorer).
    trust_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    trust_flags: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )


class JobEvaluation(Base):
    """Per-user deterministic relevance and ATS evaluation for a CanonicalJob."""

    __tablename__ = "job_evaluations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    preset_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("search_presets.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    profile_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    canonical_job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("canonical_jobs.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    verdict: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    gate_failed_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    relevance_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ats_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    matched_terms: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    missing_requirements: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    dealbreakers: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )
