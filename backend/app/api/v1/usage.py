"""API usage and monthly quota dashboard endpoint.

Purpose: Reports daily/monthly live calls, cache hit ratios, remaining Adzuna quota,
and latest call status across all registered providers.
Inputs: Authenticated User, Database session, Settings.
Outputs: UsageDashboardResponse JSON.
Architecture role: Powers the /usage dashboard view under /api/v1/usage.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.providers import UsageDashboardResponse
from app.services.usage import build_usage_dashboard

router = APIRouter(prefix="/usage", tags=["usage"])


@router.get("", response_model=UsageDashboardResponse)
async def get_usage_dashboard(
    _current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> UsageDashboardResponse:
    """Return per-provider API usage and quota dashboard metrics."""
    return await build_usage_dashboard(db=db, settings=settings)
