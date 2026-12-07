"""Pydantic v2 schemas for Application Tracker, Alert Schedules, and Delta Alert Inbox.

Purpose: Defines typed contracts for /api/v1/applications and /api/v1/alerts.
Inputs: Application status transitions, notes, cron schedule definitions.
Outputs: Validated ApplicationResponse, AlertScheduleResponse, and AlertInboxResponse models.
Architecture role: Validation boundary for Phase 4 tracker and alert endpoints.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ApplicationStatus = Literal[
    "saved",
    "applied",
    "interviewing",
    "offer",
    "rejected",
    "archived",
]


class ApplicationCreate(BaseModel):
    """Payload to save or track a job application."""

    canonical_job_id: uuid.UUID
    evaluation_id: uuid.UUID | None = None
    status: ApplicationStatus = "saved"
    notes: str = ""


class ApplicationUpdate(BaseModel):
    """Payload to update an application's Kanban status or user notes."""

    status: ApplicationStatus | None = None
    notes: str | None = None


class ApplicationResponse(BaseModel):
    """Tracked application enriched with canonical job details and JD/ATS snapshots."""

    id: uuid.UUID
    user_id: uuid.UUID
    canonical_job_id: uuid.UUID
    evaluation_id: uuid.UUID | None = None
    status: ApplicationStatus
    company: str
    title: str
    location: str
    canonical_url: str
    jd_snapshot_text: str
    ats_score_snapshot: int | None = None
    notes: str
    applied_at: datetime | None = None
    updated_at: datetime


class ApplicationListResponse(BaseModel):
    """List of tracked applications and counts per Kanban status."""

    items: list[ApplicationResponse]
    counts_by_status: dict[str, int]


class AlertScheduleCreate(BaseModel):
    """Create a recurring cron alert schedule for a SearchPreset."""

    preset_id: uuid.UUID
    cron_expr: str = Field(default="0 9 * * *", min_length=5, max_length=128)
    enabled: bool = True
    webhook_url: str | None = Field(default=None, max_length=2048)
    email_enabled: bool = False


class AlertScheduleUpdate(BaseModel):
    """Update an existing AlertSchedule."""

    cron_expr: str | None = Field(default=None, min_length=5, max_length=128)
    enabled: bool | None = None
    webhook_url: str | None = Field(default=None, max_length=2048)
    email_enabled: bool | None = None


class AlertScheduleResponse(BaseModel):
    """Persisted AlertSchedule belonging to the authenticated user."""

    id: uuid.UUID
    user_id: uuid.UUID
    preset_id: uuid.UUID
    preset_name: str
    cron_expr: str
    enabled: bool
    webhook_url: str | None = None
    email_enabled: bool
    last_run_at: datetime | None = None
    next_run_at: datetime | None = None


class AlertScheduleListResponse(BaseModel):
    """List of AlertSchedules owned by the user."""

    items: list[AlertScheduleResponse]


class AlertDeliveryResponse(BaseModel):
    """Delta alert notification for an unseen strong_match posting."""

    id: uuid.UUID
    schedule_id: uuid.UUID
    canonical_job_id: uuid.UUID
    evaluation_id: uuid.UUID
    company: str
    title: str
    location: str
    canonical_url: str
    relevance_score: int
    channel: str
    is_read: bool
    delivered_at: datetime


class AlertInboxResponse(BaseModel):
    """User's chronological alert inbox with unread badge count."""

    unread_count: int
    items: list[AlertDeliveryResponse]


class AlertRunResponse(BaseModel):
    """Result summary emitted after executing an AlertSchedule delta scan."""

    schedule_id: uuid.UUID
    evaluated_count: int
    new_alerts_created: int
    webhook_sent: bool
