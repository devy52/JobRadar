"""Adzuna-style salary estimation API endpoint.

Purpose: Provides role and location salary estimates backed by 7-day Postgres cache,
Adzuna histogram API (1,000/mo quota protected), and local posting-range fallback.
Inputs: Query parameters role, country, and location.
Outputs: SalaryEstimateResponse JSON.
Architecture role: /api/v1/salary endpoint.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.providers import SalaryEstimateResponse
from app.services.salary import get_salary_estimate

router = APIRouter(prefix="/salary", tags=["salary"])


@router.get("", response_model=SalaryEstimateResponse)
async def lookup_salary_estimate(
    role: Annotated[str, Query(min_length=2, max_length=200)],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    country: Annotated[str, Query(min_length=2, max_length=8)] = "in",
    location: Annotated[str, Query(max_length=120)] = "",
) -> SalaryEstimateResponse:
    """Estimate salary range for a target role using cache, Adzuna, or local fallback."""
    return await get_salary_estimate(
        db=db,
        settings=settings,
        role=role,
        country=country,
        location=location,
        user_id=current_user.id,
    )
