"""Alert Schedule management and Delta Alert Inbox API endpoints.

Purpose: Lets each user attach cron schedules to SearchPresets, trigger manual delta scans,
inspect unread strong_match alerts, and mark alerts read — scoped strictly to user_id.
Inputs: AlertScheduleCreate, AlertScheduleUpdate, schedule_id, delivery_id.
Outputs: AlertScheduleResponse, AlertInboxResponse, AlertRunResponse.
Architecture role: FR-8 scheduled delta alerts under /api/v1/alerts.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.security import get_current_user
from app.models.application import AlertDelivery, AlertSchedule
from app.models.job import CanonicalJob, JobEvaluation
from app.models.preset import SearchPreset
from app.models.user import User
from app.schemas.tracker import (
    AlertDeliveryResponse,
    AlertInboxResponse,
    AlertRunResponse,
    AlertScheduleCreate,
    AlertScheduleListResponse,
    AlertScheduleResponse,
    AlertScheduleUpdate,
)
from app.services.scheduler import run_alert_schedule, validate_cron_expression

router = APIRouter(prefix="/alerts", tags=["alerts"])


def _to_schedule_response(sched: AlertSchedule, preset_name: str) -> AlertScheduleResponse:
    """Map AlertSchedule ORM entity to AlertScheduleResponse."""
    return AlertScheduleResponse(
        id=sched.id,
        user_id=sched.user_id,
        preset_id=sched.preset_id,
        preset_name=preset_name,
        cron_expr=sched.cron_expr,
        enabled=sched.enabled,
        webhook_url=sched.webhook_url,
        email_enabled=sched.email_enabled,
        last_run_at=sched.last_run_at,
        next_run_at=sched.next_run_at,
    )


@router.post(
    "/schedules",
    response_model=AlertScheduleResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_schedule(
    payload: AlertScheduleCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AlertScheduleResponse:
    """Create a recurring alert schedule attached to an owned SearchPreset."""
    try:
        trigger = validate_cron_expression(payload.cron_expr)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Invalid 5-field cron expression: {exc}",
        ) from exc

    preset = (
        await db.execute(
            select(SearchPreset).where(
                SearchPreset.id == payload.preset_id,
                SearchPreset.user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if preset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Search preset not found.",
        )

    now = datetime.now(UTC)
    schedule = AlertSchedule(
        user_id=current_user.id,
        preset_id=preset.id,
        cron_expr=payload.cron_expr.strip(),
        enabled=payload.enabled,
        webhook_url=payload.webhook_url,
        email_enabled=payload.email_enabled,
        next_run_at=trigger.get_next_fire_time(None, now),
    )
    db.add(schedule)
    await db.commit()
    await db.refresh(schedule)
    return _to_schedule_response(schedule, preset.name)


@router.get("/schedules", response_model=AlertScheduleListResponse)
async def list_schedules(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AlertScheduleListResponse:
    """List all AlertSchedules belonging to the authenticated user."""
    rows = (
        await db.execute(
            select(AlertSchedule, SearchPreset.name)
            .join(SearchPreset, AlertSchedule.preset_id == SearchPreset.id)
            .where(AlertSchedule.user_id == current_user.id)
        )
    ).all()
    return AlertScheduleListResponse(
        items=[_to_schedule_response(sched, name) for sched, name in rows]
    )


@router.put("/schedules/{schedule_id}", response_model=AlertScheduleResponse)
async def update_schedule(
    schedule_id: uuid.UUID,
    payload: AlertScheduleUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AlertScheduleResponse:
    """Update cron, enabled flag, or webhook settings for an owned AlertSchedule."""
    row = (
        await db.execute(
            select(AlertSchedule, SearchPreset.name)
            .join(SearchPreset, AlertSchedule.preset_id == SearchPreset.id)
            .where(
                AlertSchedule.id == schedule_id,
                AlertSchedule.user_id == current_user.id,
            )
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alert schedule not found.",
        )
    sched, preset_name = row

    if payload.cron_expr is not None:
        try:
            trigger = validate_cron_expression(payload.cron_expr)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Invalid 5-field cron expression: {exc}",
            ) from exc
        sched.cron_expr = payload.cron_expr.strip()
        sched.next_run_at = trigger.get_next_fire_time(None, datetime.now(UTC))

    if payload.enabled is not None:
        sched.enabled = payload.enabled
    if payload.webhook_url is not None:
        sched.webhook_url = payload.webhook_url or None
    if payload.email_enabled is not None:
        sched.email_enabled = payload.email_enabled

    await db.commit()
    await db.refresh(sched)
    return _to_schedule_response(sched, preset_name)


@router.delete("/schedules/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_schedule(
    schedule_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Delete an owned AlertSchedule."""
    sched = (
        await db.execute(
            select(AlertSchedule).where(
                AlertSchedule.id == schedule_id,
                AlertSchedule.user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if sched is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alert schedule not found.",
        )
    await db.delete(sched)
    await db.commit()


@router.post("/schedules/{schedule_id}/run", response_model=AlertRunResponse)
async def trigger_schedule_run(
    schedule_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AlertRunResponse:
    """Execute an owned AlertSchedule immediately and emit unseen strong_match alerts."""
    sched = (
        await db.execute(
            select(AlertSchedule).where(
                AlertSchedule.id == schedule_id,
                AlertSchedule.user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if sched is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alert schedule not found.",
        )
    return await run_alert_schedule(db=db, settings=settings, schedule=sched)


@router.get("/inbox", response_model=AlertInboxResponse)
async def get_alert_inbox(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AlertInboxResponse:
    """List chronological delta alerts and unread count for the authenticated user."""
    rows = (
        await db.execute(
            select(AlertDelivery, CanonicalJob, JobEvaluation)
            .join(CanonicalJob, AlertDelivery.canonical_job_id == CanonicalJob.id)
            .join(JobEvaluation, AlertDelivery.evaluation_id == JobEvaluation.id)
            .where(AlertDelivery.user_id == current_user.id)
            .order_by(AlertDelivery.delivered_at.desc())
        )
    ).all()

    items: list[AlertDeliveryResponse] = []
    unread = 0
    for delivery, job, ev in rows:
        if not delivery.is_read:
            unread += 1
        items.append(
            AlertDeliveryResponse(
                id=delivery.id,
                schedule_id=delivery.schedule_id,
                canonical_job_id=delivery.canonical_job_id,
                evaluation_id=delivery.evaluation_id,
                company=job.company,
                title=job.title,
                location=job.location,
                canonical_url=job.canonical_url,
                relevance_score=ev.relevance_score,
                channel=delivery.channel,
                is_read=delivery.is_read,
                delivered_at=delivery.delivered_at,
            )
        )
    return AlertInboxResponse(unread_count=unread, items=items)


@router.post("/inbox/{delivery_id}/read", response_model=AlertDeliveryResponse)
async def mark_alert_read(
    delivery_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AlertDeliveryResponse:
    """Mark an owned AlertDelivery notification as read."""
    row = (
        await db.execute(
            select(AlertDelivery, CanonicalJob, JobEvaluation)
            .join(CanonicalJob, AlertDelivery.canonical_job_id == CanonicalJob.id)
            .join(JobEvaluation, AlertDelivery.evaluation_id == JobEvaluation.id)
            .where(
                AlertDelivery.id == delivery_id,
                AlertDelivery.user_id == current_user.id,
            )
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alert notification not found.",
        )
    delivery, job, ev = row
    delivery.is_read = True
    await db.commit()
    await db.refresh(delivery)

    return AlertDeliveryResponse(
        id=delivery.id,
        schedule_id=delivery.schedule_id,
        canonical_job_id=delivery.canonical_job_id,
        evaluation_id=delivery.evaluation_id,
        company=job.company,
        title=job.title,
        location=job.location,
        canonical_url=job.canonical_url,
        relevance_score=ev.relevance_score,
        channel=delivery.channel,
        is_read=delivery.is_read,
        delivered_at=delivery.delivered_at,
    )
