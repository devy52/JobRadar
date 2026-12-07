"""SearchPreset CRUD endpoints scoped strictly to the authenticated user.

Purpose: Lets each local Google account save, list, update, and delete custom search
filter presets covering India cities/domains, global remote, salary, and keywords.
Inputs: SearchPresetCreate, SearchPresetUpdate, and preset_id.
Outputs: SearchPresetResponse and SearchPresetListResponse.
Architecture role: /api/v1/presets customization endpoint.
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
from app.models.user import User
from app.schemas.matching import (
    SearchPresetCreate,
    SearchPresetFilters,
    SearchPresetListResponse,
    SearchPresetResponse,
    SearchPresetUpdate,
)

router = APIRouter(prefix="/presets", tags=["presets"])


def _to_preset_response(preset: SearchPreset) -> SearchPresetResponse:
    """Convert SearchPreset ORM entity to SearchPresetResponse."""
    return SearchPresetResponse(
        id=preset.id,
        user_id=preset.user_id,
        name=preset.name,
        filters=SearchPresetFilters.model_validate(preset.filters_json),
        is_default=preset.is_default,
        created_at=preset.created_at,
        updated_at=preset.updated_at,
    )


async def _get_owned_preset(
    db: AsyncSession,
    preset_id: uuid.UUID,
    user_id: uuid.UUID,
) -> SearchPreset:
    """Fetch a SearchPreset verifying user_id ownership; raise 404 otherwise."""
    result = await db.execute(
        select(SearchPreset).where(
            SearchPreset.id == preset_id,
            SearchPreset.user_id == user_id,
        )
    )
    preset = result.scalar_one_or_none()
    if preset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Search preset not found.",
        )
    return preset


@router.post("", response_model=SearchPresetResponse, status_code=status.HTTP_201_CREATED)
async def create_preset(
    payload: SearchPresetCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SearchPresetResponse:
    """Create a new saved SearchPreset for the authenticated user."""
    if payload.is_default:
        await db.execute(
            update(SearchPreset)
            .where(SearchPreset.user_id == current_user.id)
            .values(is_default=False)
        )

    preset = SearchPreset(
        user_id=current_user.id,
        name=payload.name.strip(),
        filters_json=payload.filters.model_dump(mode="json"),
        is_default=payload.is_default,
    )
    db.add(preset)
    await db.commit()
    await db.refresh(preset)
    return _to_preset_response(preset)


@router.get("", response_model=SearchPresetListResponse)
async def list_presets(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SearchPresetListResponse:
    """List all saved SearchPresets belonging to the authenticated user."""
    result = await db.execute(
        select(SearchPreset)
        .where(SearchPreset.user_id == current_user.id)
        .order_by(SearchPreset.is_default.desc(), SearchPreset.updated_at.desc())
    )
    presets = result.scalars().all()
    return SearchPresetListResponse(items=[_to_preset_response(p) for p in presets])


@router.put("/{preset_id}", response_model=SearchPresetResponse)
async def update_preset(
    preset_id: uuid.UUID,
    payload: SearchPresetUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SearchPresetResponse:
    """Update an owned SearchPreset's name, filters, or default status."""
    preset = await _get_owned_preset(db, preset_id, current_user.id)

    if payload.is_default is True:
        await db.execute(
            update(SearchPreset)
            .where(SearchPreset.user_id == current_user.id)
            .values(is_default=False)
        )
        preset.is_default = True
    elif payload.is_default is False:
        preset.is_default = False

    if payload.name is not None:
        preset.name = payload.name.strip()
    if payload.filters is not None:
        preset.filters_json = payload.filters.model_dump(mode="json")

    await db.commit()
    await db.refresh(preset)
    return _to_preset_response(preset)


@router.delete("/{preset_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_preset(
    preset_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Delete an owned SearchPreset."""
    preset = await _get_owned_preset(db, preset_id, current_user.id)
    await db.delete(preset)
    await db.commit()
