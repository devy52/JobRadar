"""Resume upload, version management, and deterministic ATS scoring API endpoints.

Purpose: Handles PDF/DOCX/TXT resume uploads, deterministic profile creation, version
switching/deletion, and ATS scoring against job descriptions — strictly scoped by user_id.
Inputs: Multipart resume uploads, Resume IDs, and AtsScoreRequest payloads.
Outputs: ResumeUploadResponse, ResumeListResponse, and AtsScoreResponse.
Architecture role: Gate 1 resume lifecycle & ATS workbench API under /api/v1/resumes.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.security import get_current_user
from app.models.resume import CandidateProfile, Resume
from app.models.user import User
from app.schemas.common import (
    AtsScoreRequest,
    AtsScoreResponse,
    CandidateProfileData,
    CandidateProfileResponse,
    ResumeListResponse,
    ResumeResponse,
    ResumeUploadResponse,
)
from app.services.ats_scorer import score_resume_against_jd
from app.services.resume_parser import (
    ResumeParseError,
    extract_text_from_bytes,
    parse_candidate_profile,
)

router = APIRouter(prefix="/resumes", tags=["resumes"])


def _to_resume_response(resume: Resume) -> ResumeResponse:
    """Map Resume ORM entity to ResumeResponse schema."""
    return ResumeResponse(
        id=resume.id,
        user_id=resume.user_id,
        label=resume.label,
        filename=resume.filename,
        mime_type=resume.mime_type,
        is_active=resume.is_active,
        created_at=resume.created_at,
        word_count=len(resume.raw_text.split()),
    )


async def _get_owned_resume(
    db: AsyncSession,
    resume_id: uuid.UUID,
    user_id: uuid.UUID,
) -> Resume:
    """Fetch a Resume verifying ownership by user_id; return 404 otherwise."""
    result = await db.execute(
        select(Resume).where(Resume.id == resume_id, Resume.user_id == user_id)
    )
    resume = result.scalar_one_or_none()
    if resume is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resume not found.",
        )
    return resume


@router.post("/upload", response_model=ResumeUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    file: Annotated[UploadFile, File(...)],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    label: Annotated[str | None, Form()] = None,
) -> ResumeUploadResponse:
    """Upload a PDF/DOCX/TXT resume, extract profile deterministically, and mark active."""
    filename = file.filename or "resume.txt"
    data = await file.read()

    try:
        raw_text = extract_text_from_bytes(
            data=data,
            filename=filename,
            max_bytes=settings.yaml.app.max_upload_bytes,
        )
    except ResumeParseError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    profile_data = parse_candidate_profile(raw_text)

    # Deactivate prior active resumes only for this user_id.
    await db.execute(
        update(Resume).where(Resume.user_id == current_user.id).values(is_active=False)
    )

    resume = Resume(
        user_id=current_user.id,
        label=(label or filename).strip()[:255],
        filename=filename[:512],
        mime_type=(file.content_type or "application/octet-stream")[:128],
        raw_text=raw_text,
        is_active=True,
    )
    db.add(resume)
    await db.flush()

    profile = CandidateProfile(
        user_id=current_user.id,
        resume_id=resume.id,
        profile_json=profile_data.model_dump(mode="json"),
    )
    db.add(profile)
    await db.commit()
    await db.refresh(resume)
    await db.refresh(profile)

    return ResumeUploadResponse(
        resume=_to_resume_response(resume),
        profile=CandidateProfileResponse(
            id=profile.id,
            user_id=profile.user_id,
            resume_id=profile.resume_id,
            profile=profile_data,
            updated_at=profile.updated_at,
        ),
    )


@router.get("", response_model=ResumeListResponse)
async def list_resumes(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ResumeListResponse:
    """List all resume versions belonging to the current authenticated user."""
    result = await db.execute(
        select(Resume)
        .where(Resume.user_id == current_user.id)
        .order_by(Resume.created_at.desc())
    )
    resumes = result.scalars().all()
    return ResumeListResponse(items=[_to_resume_response(r) for r in resumes])


@router.post("/{resume_id}/activate", response_model=ResumeResponse)
async def activate_resume(
    resume_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ResumeResponse:
    """Mark one of the user's resumes as the active search/ATS baseline."""
    resume = await _get_owned_resume(db, resume_id, current_user.id)
    await db.execute(
        update(Resume).where(Resume.user_id == current_user.id).values(is_active=False)
    )
    resume.is_active = True
    await db.commit()
    await db.refresh(resume)
    return _to_resume_response(resume)


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_resume(
    resume_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Delete a resume belonging to the authenticated user and promote next if needed."""
    resume = await _get_owned_resume(db, resume_id, current_user.id)
    was_active = resume.is_active
    await db.delete(resume)
    await db.flush()

    if was_active:
        next_resume = (
            await db.execute(
                select(Resume)
                .where(Resume.user_id == current_user.id)
                .order_by(Resume.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if next_resume is not None:
            next_resume.is_active = True

    await db.commit()


@router.post("/{resume_id}/reparse", response_model=CandidateProfileResponse)
async def reparse_resume(
    resume_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CandidateProfileResponse:
    """Deterministically re-parse an owned resume and refresh its CandidateProfile."""
    resume = await _get_owned_resume(db, resume_id, current_user.id)
    new_data = parse_candidate_profile(resume.raw_text)

    prof_res = await db.execute(
        select(CandidateProfile).where(
            CandidateProfile.resume_id == resume.id,
            CandidateProfile.user_id == current_user.id,
        )
    )
    profile_row = prof_res.scalar_one_or_none()
    if profile_row is None:
        profile_row = CandidateProfile(
            user_id=current_user.id,
            resume_id=resume.id,
            profile_json=new_data.model_dump(mode="json"),
        )
        db.add(profile_row)
    else:
        existing = CandidateProfileData.model_validate(profile_row.profile_json)
        # Preserve manual user preferences while refreshing extracted resume facts.
        new_data = new_data.model_copy(
            update={
                "expected_salary_min": existing.expected_salary_min,
                "notice_period": existing.notice_period,
            }
        )
        profile_row.profile_json = new_data.model_dump(mode="json")

    await db.commit()
    await db.refresh(profile_row)
    return CandidateProfileResponse(
        id=profile_row.id,
        user_id=profile_row.user_id,
        resume_id=profile_row.resume_id,
        profile=new_data,
        updated_at=profile_row.updated_at,
    )


@router.post("/{resume_id}/ats-score", response_model=AtsScoreResponse)
async def compute_ats_score(
    resume_id: uuid.UUID,
    payload: AtsScoreRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AtsScoreResponse:
    """Deterministically score an owned resume and its profile against a target JD."""
    resume = await _get_owned_resume(db, resume_id, current_user.id)
    prof_res = await db.execute(
        select(CandidateProfile).where(
            CandidateProfile.resume_id == resume.id,
            CandidateProfile.user_id == current_user.id,
        )
    )
    profile_row = prof_res.scalar_one_or_none()
    profile_data = (
        CandidateProfileData.model_validate(profile_row.profile_json)
        if profile_row is not None
        else parse_candidate_profile(resume.raw_text)
    )
    return score_resume_against_jd(
        resume_text=resume.raw_text,
        profile=profile_data,
        jd_text=payload.jd_text,
        weights=settings.yaml.scoring.ats_weights,
        required_terms=payload.required_terms,
        preferred_terms=payload.preferred_terms,
    )
