"""Application Tracker REST API endpoints scoped strictly by user_id.

Purpose: Supports Kanban/list job application tracking (Saved -> Applied -> Interviewing ->
Offer / Rejected / Archived) with preserved JD and ATS score snapshots.
Inputs: ApplicationCreate, ApplicationUpdate, status filter.
Outputs: ApplicationResponse and ApplicationListResponse with status counts.
Architecture role: FR-8 application tracker under /api/v1/applications.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.security import get_current_user
from app.models.application import Application
from app.models.job import CanonicalJob, JobEvaluation
from app.models.user import User
from app.schemas.tracker import (
    ApplicationCreate,
    ApplicationListResponse,
    ApplicationResponse,
    ApplicationStatus,
    ApplicationUpdate,
)

router = APIRouter(prefix="/applications", tags=["applications"])

ALL_STATUSES: tuple[ApplicationStatus, ...] = (
    "saved",
    "applied",
    "interviewing",
    "offer",
    "rejected",
    "archived",
)


def _to_app_response(app_row: Application, job: CanonicalJob) -> ApplicationResponse:
    """Combine Application ORM entity with CanonicalJob summary fields."""
    return ApplicationResponse(
        id=app_row.id,
        user_id=app_row.user_id,
        canonical_job_id=app_row.canonical_job_id,
        evaluation_id=app_row.evaluation_id,
        status=app_row.status,  # type: ignore[arg-type]
        company=job.company,
        title=job.title,
        location=job.location,
        canonical_url=job.canonical_url,
        jd_snapshot_text=app_row.jd_snapshot_text,
        ats_score_snapshot=app_row.ats_score_snapshot,
        notes=app_row.notes,
        applied_at=app_row.applied_at,
        updated_at=app_row.updated_at,
    )


@router.post("", response_model=ApplicationResponse, status_code=status.HTTP_201_CREATED)
async def create_application(
    payload: ApplicationCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ApplicationResponse:
    """Save a canonical job to the user's Application Tracker with JD & ATS snapshot."""
    job = (
        await db.execute(select(CanonicalJob).where(CanonicalJob.id == payload.canonical_job_id))
    ).scalar_one_or_none()
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job posting not found.",
        )

    existing = (
        await db.execute(
            select(Application).where(
                Application.user_id == current_user.id,
                Application.canonical_job_id == job.id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Job is already saved in your Application Tracker.",
        )

    ats_snapshot: int | None = None
    resolved_eval_id: uuid.UUID | None = None
    if payload.evaluation_id is not None:
        ev = (
            await db.execute(
                select(JobEvaluation).where(
                    JobEvaluation.id == payload.evaluation_id,
                    JobEvaluation.user_id == current_user.id,
                )
            )
        ).scalar_one_or_none()
        if ev is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Evaluation not found.",
            )
        ats_snapshot = ev.ats_score
        resolved_eval_id = ev.id
    else:
        latest_ev = (
            await db.execute(
                select(JobEvaluation)
                .where(
                    JobEvaluation.user_id == current_user.id,
                    JobEvaluation.canonical_job_id == job.id,
                )
                .order_by(JobEvaluation.evaluated_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if latest_ev is not None:
            ats_snapshot = latest_ev.ats_score
            resolved_eval_id = latest_ev.id

    now = datetime.now(UTC)
    app_row = Application(
        user_id=current_user.id,
        canonical_job_id=job.id,
        evaluation_id=resolved_eval_id,
        status=payload.status,
        jd_snapshot_text=job.description_text,
        ats_score_snapshot=ats_snapshot,
        notes=payload.notes,
        applied_at=now if payload.status == "applied" else None,
        updated_at=now,
    )
    db.add(app_row)
    await db.commit()
    await db.refresh(app_row)
    return _to_app_response(app_row, job)


@router.get("", response_model=ApplicationListResponse)
async def list_applications(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    status_filter: Annotated[ApplicationStatus | None, Query(alias="status")] = None,
) -> ApplicationListResponse:
    """List tracked applications for the authenticated user with Kanban status counts."""
    rows = (
        await db.execute(
            select(Application, CanonicalJob)
            .join(CanonicalJob, Application.canonical_job_id == CanonicalJob.id)
            .where(Application.user_id == current_user.id)
            .order_by(Application.updated_at.desc())
        )
    ).all()

    counts: dict[str, int] = {st: 0 for st in ALL_STATUSES}
    items: list[ApplicationResponse] = []
    for app_row, job in rows:
        if app_row.status in counts:
            counts[app_row.status] += 1
        if status_filter is None or app_row.status == status_filter:
            items.append(_to_app_response(app_row, job))

    return ApplicationListResponse(items=items, counts_by_status=counts)


@router.patch("/{application_id}", response_model=ApplicationResponse)
async def update_application(
    application_id: uuid.UUID,
    payload: ApplicationUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ApplicationResponse:
    """Update status or notes for an owned Application."""
    row = (
        await db.execute(
            select(Application, CanonicalJob)
            .join(CanonicalJob, Application.canonical_job_id == CanonicalJob.id)
            .where(
                Application.id == application_id,
                Application.user_id == current_user.id,
            )
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found.",
        )
    app_row, job = row

    if payload.status is not None:
        app_row.status = payload.status
        if payload.status == "applied" and app_row.applied_at is None:
            app_row.applied_at = datetime.now(UTC)
    if payload.notes is not None:
        app_row.notes = payload.notes

    await db.commit()
    await db.refresh(app_row)
    return _to_app_response(app_row, job)


@router.delete("/{application_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_application(
    application_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Remove an owned application from the tracker."""
    app_row = (
        await db.execute(
            select(Application).where(
                Application.id == application_id,
                Application.user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if app_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found.",
        )
    await db.delete(app_row)
    await db.commit()
