"""Scrollable browse-and-decide job feed and precision evaluation API endpoints.

Purpose: Exposes paginated job browsing across all India/global providers enriched with
user-specific evaluations, plus precision matching trigger (/api/v1/jobs/evaluate).
Inputs: Query filters, pagination/sort parameters, and EvaluateRunRequest.
Outputs: JobFeedResponse, JobFeedItem, and EvaluateRunResponse.
Architecture role: Primary scrollable job feed and matching trigger under /api/v1/jobs.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.profiles import upsert_profile_search_preset
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.security import get_current_user
from app.models.job import CanonicalJob, JobEvaluation
from app.models.preset import SearchPreset
from app.models.resume import CandidateProfile, Resume
from app.models.user import User
from app.providers.base import ProviderQuery
from app.providers.normalization import strip_html
from app.schemas.common import CandidateProfileData
from app.schemas.matching import (
    EvaluateRunRequest,
    EvaluateRunResponse,
    JobEvaluationSummary,
    JobFeedItem,
    JobFeedResponse,
    ScanJobsRequest,
    ScanJobsResponse,
    SearchPresetFilters,
    TrustRescoreResponse,
    VerdictCounts,
)
from app.services.ingestion import ingest_jobs
from app.services.matcher import evaluate_jobs_for_preset
from app.services.trust import TrustJobInput, get_trust_scorer

router = APIRouter(prefix="/jobs", tags=["jobs"])


def _to_eval_summary(ev: JobEvaluation | None) -> JobEvaluationSummary | None:
    """Map JobEvaluation ORM entity to JobEvaluationSummary."""
    if ev is None:
        return None
    return JobEvaluationSummary(
        id=ev.id,
        verdict=ev.verdict,  # type: ignore[arg-type]
        gate_failed_at=ev.gate_failed_at,
        relevance_score=ev.relevance_score,
        ats_score=ev.ats_score,
        matched_terms=list(ev.matched_terms or []),
        missing_requirements=list(ev.missing_requirements or []),
        dealbreakers=list(ev.dealbreakers or []),
        evaluated_at=ev.evaluated_at,
    )


def _to_feed_item(job: CanonicalJob, ev: JobEvaluation | None) -> JobFeedItem:
    """Combine CanonicalJob and optional JobEvaluation into a JobFeedItem."""
    return JobFeedItem(
        id=job.id,
        canonical_url=job.canonical_url,
        source_urls=list(job.source_urls or []),
        company=strip_html(job.company),
        title=strip_html(job.title),
        domain_category=job.domain_category,
        location=job.location,
        country=job.country,
        state_region=job.state_region,
        city=job.city,
        work_mode=job.work_mode,
        salary_min=job.salary_min,
        salary_max=job.salary_max,
        salary_currency=job.salary_currency,
        employment_type=job.employment_type,
        seniority=job.seniority,
        description_text=strip_html(job.description_text),
        is_agency=job.is_agency,
        trust_score=job.trust_score,
        trust_flags=list(job.trust_flags or []),
        posted_at=job.posted_at,
        last_seen_at=job.last_seen_at,
        evaluation=_to_eval_summary(ev),
    )


def _sort_timestamp(job: CanonicalJob) -> float:
    """Return sortable UTC timestamp for newest ordering."""
    dt = job.posted_at or job.last_seen_at
    aware = dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
    return aware.timestamp()


@router.post("/evaluate", response_model=EvaluateRunResponse)
async def run_evaluation(
    payload: EvaluateRunRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> EvaluateRunResponse:
    """Evaluate active jobs against an owned SearchPreset and active/selected Resume."""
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

    resume_stmt = select(Resume).where(Resume.user_id == current_user.id)
    if payload.resume_id is not None:
        resume_stmt = resume_stmt.where(Resume.id == payload.resume_id)
    else:
        resume_stmt = resume_stmt.where(Resume.is_active.is_(True))

    resume = (await db.execute(resume_stmt)).scalar_one_or_none()
    if resume is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active resume not found. Upload a resume first.",
        )

    profile = (
        await db.execute(
            select(CandidateProfile).where(
                CandidateProfile.resume_id == resume.id,
                CandidateProfile.user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Candidate profile not found for resume.",
        )

    return await evaluate_jobs_for_preset(
        db=db,
        settings=settings,
        user_id=current_user.id,
        preset=preset,
        resume=resume,
        profile_row=profile,
        max_llm_judgements=payload.max_llm_judgements,
    )


@router.post("/scan", response_model=ScanJobsResponse)
async def scan_jobs(
    payload: ScanJobsRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ScanJobsResponse:
    """One-click scan combining ingestion and precision matching using active Profile/Preset."""
    resume = (
        await db.execute(
            select(Resume).where(Resume.user_id == current_user.id, Resume.is_active.is_(True))
        )
    ).scalar_one_or_none()
    profile: CandidateProfile | None = None
    profile_data: CandidateProfileData | None = None
    if resume is not None:
        profile = (
            await db.execute(
                select(CandidateProfile).where(
                    CandidateProfile.resume_id == resume.id,
                    CandidateProfile.user_id == current_user.id,
                )
            )
        ).scalar_one_or_none()
        if profile is not None:
            profile_data = CandidateProfileData.model_validate(profile.profile_json)

    preset: SearchPreset | None = None
    if payload.preset_id is not None:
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
    else:
        preset = (
            await db.execute(
                select(SearchPreset)
                .where(SearchPreset.user_id == current_user.id)
                .order_by(SearchPreset.is_default.desc(), SearchPreset.updated_at.desc())
            )
        ).scalars().first()
        if preset is None and profile is not None:
            preset = await upsert_profile_search_preset(db, current_user.id, profile)

    preset_filters = (
        SearchPresetFilters.model_validate(preset.filters_json or {})
        if preset is not None
        else None
    )

    keywords = payload.keywords.strip()
    if not keywords and preset_filters and preset_filters.target_titles:
        keywords = preset_filters.target_titles[0]
    elif not keywords and profile_data and profile_data.target_titles:
        keywords = profile_data.target_titles[0]

    location = payload.location.strip()
    if not location and preset_filters and preset_filters.allowed_cities:
        location = preset_filters.allowed_cities[0]
    elif not location and profile_data:
        location = (
            profile_data.current_location
            or (profile_data.locations[0] if profile_data.locations else "")
        )

    country = payload.country.strip().lower()
    if not country and preset_filters and preset_filters.allowed_countries:
        country = preset_filters.allowed_countries[0].strip().lower()
    elif not country and profile_data and profile_data.preferred_countries:
        country = profile_data.preferred_countries[0].strip().lower()
    if not country or country == "global":
        country = "in"

    include_global_remote = (
        payload.include_global_remote_feeds
        if payload.include_global_remote_feeds is not None
        else (
            preset_filters.include_global_remote_feeds
            if preset_filters is not None
            else (
                profile_data.include_global_remote_feeds
                if profile_data is not None
                else True
            )
        )
    )

    provider_names = (
        preset_filters.allowed_providers
        if preset_filters and preset_filters.allowed_providers
        else None
    )
    excluded_providers = list(preset_filters.excluded_providers) if preset_filters else []

    ingest_res = await ingest_jobs(
        db=db,
        settings=settings,
        query=ProviderQuery(keywords=keywords, location=location, country=country),
        provider_names=provider_names,
        include_global_remote_feeds=include_global_remote,
        excluded_providers=excluded_providers,
        user_id=current_user.id,
    )

    used_providers = [
        r.provider_name for r in ingest_res.provider_results if r.status == "ok"
    ]

    eval_res: EvaluateRunResponse | None = None
    if preset is not None and resume is not None and profile is not None:
        eval_res = await evaluate_jobs_for_preset(
            db=db,
            settings=settings,
            user_id=current_user.id,
            preset=preset,
            resume=resume,
            profile_row=profile,
            max_llm_judgements=payload.max_llm_judgements,
        )

    if not used_providers and not include_global_remote:
        message = (
            "No India job providers are configured in .env yet (add ADZUNA_APP_ID/KEY, "
            "JOOBLE_API_KEY, or CAREERJET_AFFID in System tab or .env)."
        )
    elif eval_res is not None:
        message = (
            f"Scanned {len(used_providers)} source(s): {ingest_res.total_fetched} fetched, "
            f"{ingest_res.total_inserted} new. Evaluated {eval_res.evaluated_count} job(s) "
            f"({eval_res.strong_match_count} Strong Match)."
        )
    else:
        message = (
            f"Scanned {len(used_providers)} source(s): {ingest_res.total_fetched} fetched, "
            f"{ingest_res.total_inserted} new. Upload a resume in Profile to score matches."
        )

    return ScanJobsResponse(
        preset_id=preset.id if preset is not None else None,
        fetched_count=ingest_res.total_fetched,
        inserted_count=ingest_res.total_inserted,
        deduplicated_count=ingest_res.total_deduplicated,
        evaluated_count=eval_res.evaluated_count if eval_res else 0,
        strong_match_count=eval_res.strong_match_count if eval_res else 0,
        stretch_count=eval_res.stretch_count if eval_res else 0,
        reject_count=eval_res.reject_count if eval_res else 0,
        configured_providers_used=used_providers,
        message=message,
    )


@router.post("/rescore-trust", response_model=TrustRescoreResponse)
async def rescore_jobs_trust(
    _current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TrustRescoreResponse:
    """Recompute trust_score and trust_flags across active canonical jobs."""
    scorer = get_trust_scorer(settings.yaml.trust.scorer)
    jobs = (
        await db.execute(select(CanonicalJob).where(CanonicalJob.is_active.is_(True)))
    ).scalars().all()

    high_risk_count = 0
    min_threshold = settings.yaml.scam_detection.min_trust_score_default
    for job in jobs:
        assessment = await scorer.score(
            TrustJobInput(
                title=job.title,
                company=job.company,
                canonical_url=job.canonical_url,
                description_text=job.description_text,
                salary_min=job.salary_min,
                salary_max=job.salary_max,
                salary_currency=job.salary_currency,
            )
        )
        job.trust_score = assessment.trust_score
        job.trust_flags = assessment.flags
        if assessment.trust_score is not None and assessment.trust_score < min_threshold:
            high_risk_count += 1

    await db.commit()
    return TrustRescoreResponse(
        rescored_count=len(jobs),
        high_risk_count=high_risk_count,
        scorer=scorer.name,
    )


@router.get("", response_model=JobFeedResponse)
async def list_job_feed(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    preset_id: Annotated[uuid.UUID | None, Query()] = None,
    verdict: Annotated[
        Literal["all", "strong_match", "stretch", "reject", "unevaluated"],
        Query(),
    ] = "all",
    domain: Annotated[str | None, Query(max_length=64)] = None,
    country: Annotated[str | None, Query(max_length=32)] = None,
    city: Annotated[str | None, Query(max_length=128)] = None,
    work_mode: Annotated[str | None, Query(max_length=32)] = None,
    date_posted: Annotated[Literal["any", "24h", "week", "month"], Query()] = "any",
    seniority: Annotated[str | None, Query(max_length=32)] = None,
    employment_type: Annotated[str | None, Query(max_length=32)] = None,
    min_salary: Annotated[float | None, Query(ge=0.0)] = None,
    direct_only: Annotated[bool, Query()] = False,
    search: Annotated[str | None, Query(max_length=200)] = None,
    sort: Annotated[
        Literal["relevance", "ats_score", "salary", "newest"],
        Query(),
    ] = "relevance",
) -> JobFeedResponse:
    """Return paginated scrollable job feed filtered by browse controls and preset verdicts."""
    resolved_preset_id = preset_id
    if resolved_preset_id is not None:
        owned_preset = (
            await db.execute(
                select(SearchPreset.id).where(
                    SearchPreset.id == resolved_preset_id,
                    SearchPreset.user_id == current_user.id,
                )
            )
        ).scalar_one_or_none()
        if owned_preset is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Search preset not found.",
            )
    else:
        resolved_preset_id = (
            await db.execute(
                select(SearchPreset.id)
                .where(
                    SearchPreset.user_id == current_user.id,
                    SearchPreset.is_default.is_(True),
                )
                .limit(1)
            )
        ).scalar_one_or_none()

    job_stmt = select(CanonicalJob).where(CanonicalJob.is_active.is_(True))
    if domain and domain.lower() != "all":
        job_stmt = job_stmt.where(CanonicalJob.domain_category == domain.strip().lower())
    if country:
        job_stmt = job_stmt.where(CanonicalJob.country == country.strip().upper())
    if work_mode:
        modes = [m.strip().lower() for m in work_mode.split(",") if m.strip()]
        if len(modes) == 1:
            job_stmt = job_stmt.where(CanonicalJob.work_mode == modes[0])
        elif modes:
            job_stmt = job_stmt.where(CanonicalJob.work_mode.in_(modes))
    if seniority:
        job_stmt = job_stmt.where(CanonicalJob.seniority == seniority.strip().lower())
    if employment_type:
        job_stmt = job_stmt.where(CanonicalJob.employment_type == employment_type.strip().lower())
    if direct_only:
        job_stmt = job_stmt.where(CanonicalJob.is_agency.is_(False))

    jobs = (await db.execute(job_stmt)).scalars().all()

    cutoff_dt: datetime | None = None
    if date_posted == "24h":
        cutoff_dt = datetime.now(UTC) - timedelta(hours=24)
    elif date_posted == "week":
        cutoff_dt = datetime.now(UTC) - timedelta(days=7)
    elif date_posted == "month":
        cutoff_dt = datetime.now(UTC) - timedelta(days=30)

    city_filter = city.strip().lower() if city and city.strip() else None
    search_filter = search.strip().lower() if search and search.strip() else None
    filtered_jobs: list[CanonicalJob] = []
    for job in jobs:
        if cutoff_dt is not None:
            ref_dt = job.posted_at or job.last_seen_at
            aware_dt = (
                ref_dt.replace(tzinfo=UTC) if ref_dt.tzinfo is None else ref_dt.astimezone(UTC)
            )
            if aware_dt < cutoff_dt:
                continue
        if min_salary is not None:
            ceiling = job.salary_max if job.salary_max is not None else job.salary_min
            if ceiling is None or ceiling < min_salary:
                continue
        if city_filter and city_filter not in f"{job.city} {job.location}".lower():
            continue
        if search_filter and (
            search_filter not in f"{job.title} {job.company} {job.description_text}".lower()
        ):
            continue
        filtered_jobs.append(job)

    eval_map: dict[uuid.UUID, JobEvaluation] = {}
    if resolved_preset_id is not None and filtered_jobs:
        eval_rows = (
            await db.execute(
                select(JobEvaluation).where(
                    JobEvaluation.user_id == current_user.id,
                    JobEvaluation.preset_id == resolved_preset_id,
                )
            )
        ).scalars().all()
        for row in eval_rows:
            prev = eval_map.get(row.canonical_job_id)
            if prev is None or row.evaluated_at > prev.evaluated_at:
                eval_map[row.canonical_job_id] = row

    counts = VerdictCounts()
    paired: list[tuple[CanonicalJob, JobEvaluation | None]] = []
    for job in filtered_jobs:
        ev = eval_map.get(job.id)
        if ev is None:
            counts.unevaluated += 1
        elif ev.verdict == "strong_match":
            counts.strong_match += 1
        elif ev.verdict == "stretch":
            counts.stretch += 1
        else:
            counts.reject += 1

        if (
            verdict == "all"
            or (verdict == "unevaluated" and ev is None)
            or (ev is not None and ev.verdict == verdict)
        ):
            paired.append((job, ev))

    if sort == "relevance":
        paired.sort(
            key=lambda pair: (
                pair[1].relevance_score if pair[1] is not None else -1,
                _sort_timestamp(pair[0]),
            ),
            reverse=True,
        )
    elif sort == "ats_score":
        paired.sort(
            key=lambda pair: (
                pair[1].ats_score if pair[1] is not None else -1,
                _sort_timestamp(pair[0]),
            ),
            reverse=True,
        )
    elif sort == "salary":
        paired.sort(
            key=lambda pair: (
                pair[0].salary_max
                if pair[0].salary_max is not None
                else (pair[0].salary_min if pair[0].salary_min is not None else -1.0),
                _sort_timestamp(pair[0]),
            ),
            reverse=True,
        )
    else:
        paired.sort(key=lambda pair: _sort_timestamp(pair[0]), reverse=True)

    total = len(paired)
    offset = (page - 1) * page_size
    page_slice = paired[offset : offset + page_size]
    has_more = (offset + len(page_slice)) < total

    return JobFeedResponse(
        items=[_to_feed_item(job, ev) for job, ev in page_slice],
        total=total,
        page=page,
        page_size=page_size,
        has_more=has_more,
        counts_by_verdict=counts,
    )


@router.get("/{job_id}", response_model=JobFeedItem)
async def get_job_detail(
    job_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    preset_id: Annotated[uuid.UUID | None, Query()] = None,
) -> JobFeedItem:
    """Return full canonical job details and optional user evaluation."""
    job = (
        await db.execute(select(CanonicalJob).where(CanonicalJob.id == job_id))
    ).scalar_one_or_none()
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job posting not found.",
        )

    ev: JobEvaluation | None = None
    if preset_id is not None:
        ev = (
            await db.execute(
                select(JobEvaluation)
                .where(
                    JobEvaluation.user_id == current_user.id,
                    JobEvaluation.preset_id == preset_id,
                    JobEvaluation.canonical_job_id == job.id,
                )
                .order_by(JobEvaluation.evaluated_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
    return _to_feed_item(job, ev)
