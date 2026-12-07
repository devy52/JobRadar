"""APScheduler factory and unseen-job delta alert runner.

Purpose: Validates 5-field cron schedules, evaluates active jobs for a scheduled SearchPreset,
detects unseen strong_match postings against alert_deliveries, and emits in-app + optional
webhook notifications.
Inputs: AsyncSession, Settings, AlertSchedule ORM entity, optional httpx.AsyncClient.
Outputs: AlertDelivery rows and AlertRunResponse summary.
Architecture role: Automated delta monitoring service backing /api/v1/alerts.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.application import AlertDelivery, AlertSchedule
from app.models.job import CanonicalJob, JobEvaluation
from app.models.preset import SearchPreset
from app.models.resume import CandidateProfile, Resume
from app.providers.base import DEFAULT_HTTP_TIMEOUT_SECONDS, DEFAULT_USER_AGENT
from app.schemas.tracker import AlertRunResponse
from app.services.matcher import evaluate_jobs_for_preset


def validate_cron_expression(cron_expr: str) -> CronTrigger:
    """Parse a standard 5-field crontab expression into an APScheduler CronTrigger."""
    cleaned = cron_expr.strip()
    return CronTrigger.from_crontab(cleaned, timezone=UTC)


def create_scheduler() -> AsyncIOScheduler:
    """Create an AsyncIOScheduler configured in UTC for recurring JobRadar preset scans."""
    return AsyncIOScheduler(timezone=UTC)


async def run_alert_schedule(
    db: AsyncSession,
    settings: Settings,
    schedule: AlertSchedule,
    *,
    client: httpx.AsyncClient | None = None,
) -> AlertRunResponse:
    """Execute a preset evaluation and emit delta AlertDeliveries for unseen strong matches."""
    preset = (
        await db.execute(
            select(SearchPreset).where(
                SearchPreset.id == schedule.preset_id,
                SearchPreset.user_id == schedule.user_id,
            )
        )
    ).scalar_one_or_none()
    if preset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Associated search preset not found.",
        )

    resume = (
        await db.execute(
            select(Resume).where(
                Resume.user_id == schedule.user_id,
                Resume.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if resume is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Upload and activate a resume before running alert scans.",
        )

    profile = (
        await db.execute(
            select(CandidateProfile).where(
                CandidateProfile.resume_id == resume.id,
                CandidateProfile.user_id == schedule.user_id,
            )
        )
    ).scalar_one_or_none()
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Candidate profile missing for active resume.",
        )

    eval_summary = await evaluate_jobs_for_preset(
        db=db,
        settings=settings,
        user_id=schedule.user_id,
        preset=preset,
        resume=resume,
        profile_row=profile,
    )

    strong_rows = (
        await db.execute(
            select(JobEvaluation, CanonicalJob)
            .join(CanonicalJob, JobEvaluation.canonical_job_id == CanonicalJob.id)
            .where(
                JobEvaluation.user_id == schedule.user_id,
                JobEvaluation.preset_id == preset.id,
                JobEvaluation.verdict == "strong_match",
            )
        )
    ).all()

    already_delivered_ids = set(
        (
            await db.execute(
                select(AlertDelivery.canonical_job_id).where(
                    AlertDelivery.user_id == schedule.user_id,
                    AlertDelivery.schedule_id == schedule.id,
                )
            )
        )
        .scalars()
        .all()
    )

    now = datetime.now(UTC)
    new_matches: list[tuple[JobEvaluation, CanonicalJob]] = []
    for ev, job in strong_rows:
        if job.id in already_delivered_ids:
            continue
        already_delivered_ids.add(job.id)
        db.add(
            AlertDelivery(
                user_id=schedule.user_id,
                schedule_id=schedule.id,
                canonical_job_id=job.id,
                evaluation_id=ev.id,
                channel="in_app",
                is_read=False,
                delivered_at=now,
            )
        )
        new_matches.append((ev, job))

    webhook_sent = False
    if schedule.webhook_url and new_matches:
        webhook_payload: dict[str, Any] = {
            "app": settings.yaml.app.name,
            "preset_name": preset.name,
            "new_strong_matches": [
                {
                    "title": job.title,
                    "company": job.company,
                    "location": job.location,
                    "url": job.canonical_url,
                    "relevance_score": ev.relevance_score,
                }
                for ev, job in new_matches
            ],
        }
        owns_client = client is None
        http_client = client or httpx.AsyncClient(timeout=DEFAULT_HTTP_TIMEOUT_SECONDS)
        try:
            resp = await http_client.post(
                schedule.webhook_url,
                json=webhook_payload,
                headers={"User-Agent": DEFAULT_USER_AGENT},
            )
            webhook_sent = resp.status_code < 400
        except httpx.HTTPError:
            webhook_sent = False
        finally:
            if owns_client:
                await http_client.aclose()

    trigger = validate_cron_expression(schedule.cron_expr)
    schedule.last_run_at = now
    schedule.next_run_at = trigger.get_next_fire_time(None, now)
    await db.commit()

    return AlertRunResponse(
        schedule_id=schedule.id,
        evaluated_count=eval_summary.evaluated_count,
        new_alerts_created=len(new_matches),
        webhook_sent=webhook_sent,
    )
