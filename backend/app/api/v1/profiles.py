"""CandidateProfile inspection and manual editing API endpoints.

Purpose: Allows users to inspect their active extracted CandidateProfile and apply
manual corrections/overrides scoped strictly to current_user.id.
Inputs: CandidateProfileUpdate payloads and profile_id.
Outputs: CandidateProfileResponse JSON.
Architecture role: Human-in-the-loop Gate 1 profile refinement endpoint.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.security import get_current_user
from app.models.preset import SearchPreset
from app.models.resume import CandidateProfile, Resume
from app.models.user import User
from app.schemas.common import (
    CandidateProfileData,
    CandidateProfileResponse,
    CandidateProfileUpdate,
)
from app.schemas.matching import SearchPresetFilters, SearchPresetResponse

router = APIRouter(prefix="/profiles", tags=["profiles"])


@router.get("/active", response_model=CandidateProfileResponse)
async def get_active_profile(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CandidateProfileResponse:
    """Fetch the CandidateProfile associated with the user's active resume."""
    stmt = (
        select(CandidateProfile)
        .join(Resume, CandidateProfile.resume_id == Resume.id)
        .where(
            CandidateProfile.user_id == current_user.id,
            Resume.user_id == current_user.id,
            Resume.is_active.is_(True),
        )
        .order_by(CandidateProfile.updated_at.desc())
    )
    result = await db.execute(stmt)
    profile = result.scalar_one_or_none()
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active candidate profile found. Upload a resume first.",
        )
    return CandidateProfileResponse(
        id=profile.id,
        user_id=profile.user_id,
        resume_id=profile.resume_id,
        profile=CandidateProfileData.model_validate(profile.profile_json),
        updated_at=profile.updated_at,
    )


@router.put("/{profile_id}", response_model=CandidateProfileResponse)
async def update_profile(
    profile_id: uuid.UUID,
    payload: CandidateProfileUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CandidateProfileResponse:
    """Persist manual edits to an owned CandidateProfile."""
    result = await db.execute(
        select(CandidateProfile).where(
            CandidateProfile.id == profile_id,
            CandidateProfile.user_id == current_user.id,
        )
    )
    profile = result.scalar_one_or_none()
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Candidate profile not found.",
        )

    current_data = CandidateProfileData.model_validate(profile.profile_json)
    updates = payload.model_dump(exclude_none=True)
    merged = CandidateProfileData.model_validate({**current_data.model_dump(), **updates})
    if payload.certifications_detailed is not None and payload.credentials is None:
        merged = merged.model_copy(
            update={
                "credentials": list(
                    dict.fromkeys(
                        c.name.strip() for c in merged.certifications_detailed if c.name.strip()
                    )
                )
            }
        )
    if payload.education_detailed is not None and payload.education is None:
        merged = merged.model_copy(
            update={
                "education": list(
                    dict.fromkeys(
                        (e.degree.strip() or e.school.strip())
                        for e in merged.education_detailed
                        if (e.degree.strip() or e.school.strip())
                    )
                )
            }
        )
    profile.profile_json = merged.model_dump(mode="json")

    await db.commit()
    await db.refresh(profile)

    return CandidateProfileResponse(
        id=profile.id,
        user_id=profile.user_id,
        resume_id=profile.resume_id,
        profile=merged,
        updated_at=profile.updated_at,
    )


async def upsert_profile_search_preset(
    db: AsyncSession,
    user_id: uuid.UUID,
    profile: CandidateProfile,
) -> SearchPreset:
    """Create or update the user's default 'Profile Search' preset from a CandidateProfile."""
    data = CandidateProfileData.model_validate(profile.profile_json)
    fallback_cities = [data.current_location] if data.current_location else []
    cities = list(
        dict.fromkeys(
            loc.strip()
            for loc in (data.locations or fallback_cities)
            if loc.strip()
        )
    )
    nice_keywords = list(dict.fromkeys([*data.credentials, *data.skills[:10]]))
    filters = SearchPresetFilters(
        domains=data.domains or ["all"],
        target_titles=data.target_titles,
        allowed_work_modes=data.work_modes,
        allowed_countries=data.preferred_countries,
        allowed_cities=cities,
        employment_types=data.employment_types,
        min_salary=data.expected_salary_min,
        salary_currency=data.salary_currency or "INR",
        nice_to_have_keywords=nice_keywords,
        direct_only=True,
        include_global_remote_feeds=data.include_global_remote_feeds,
    )

    await db.execute(
        update(SearchPreset)
        .where(SearchPreset.user_id == user_id)
        .values(is_default=False)
    )

    preset = (
        await db.execute(
            select(SearchPreset).where(
                SearchPreset.user_id == user_id,
                SearchPreset.name == "Profile Search",
            )
        )
    ).scalar_one_or_none()

    if preset is None:
        preset = SearchPreset(
            user_id=user_id,
            name="Profile Search",
            filters_json=filters.model_dump(mode="json"),
            is_default=True,
        )
        db.add(preset)
    else:
        preset.filters_json = filters.model_dump(mode="json")
        preset.is_default = True

    await db.commit()
    await db.refresh(preset)
    return preset


@router.post("/{profile_id}/sync-preset", response_model=SearchPresetResponse)
async def sync_profile_to_preset(
    profile_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SearchPresetResponse:
    """Create or update the user's default 'Profile Search' preset from their active profile."""
    profile = (
        await db.execute(
            select(CandidateProfile).where(
                CandidateProfile.id == profile_id,
                CandidateProfile.user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Candidate profile not found.",
        )

    preset = await upsert_profile_search_preset(db, current_user.id, profile)
    return SearchPresetResponse(
        id=preset.id,
        user_id=preset.user_id,
        name=preset.name,
        filters=SearchPresetFilters.model_validate(preset.filters_json),
        is_default=preset.is_default,
        created_at=preset.created_at,
        updated_at=preset.updated_at,
    )
