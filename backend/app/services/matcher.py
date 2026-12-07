"""Precision multi-gate matching service (deterministic hard gates + optional free-LLM judge).

Purpose: Evaluates canonical jobs against a user's active CandidateProfile and SearchPreset
through Gate 2 (zero-leak deterministic hard filters), Gate 3 (ATS + title/domain scoring),
and bounded Gate 4 (NVIDIA Build -> Gemini Free -> OpenRouter precision judge with a
deterministic mandatory-requirement post-check guard).
Inputs: CanonicalJob rows, CandidateProfile, Resume, SearchPresetFilters, Settings.
Outputs: JobEvaluation records and EvaluateRunResponse telemetry.
Architecture role: Core relevance engine enforcing JobRadar's precision invariants.
"""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import AtsWeightsConfig, Settings
from app.models.job import CanonicalJob, JobEvaluation
from app.models.preset import SearchPreset
from app.models.resume import CandidateProfile, Resume
from app.providers.normalization import normalize_title
from app.providers.registry import GLOBAL_REMOTE_TECH_PROVIDERS
from app.schemas.common import CandidateProfileData
from app.schemas.matching import EvaluateRunResponse, SearchPresetFilters
from app.services.ats_scorer import score_resume_against_jd
from app.services.llm_router import FreeTierLlmRouter, LlmRouterError

UNDISCLOSED_SALARY_PENALTY = 10
JUDGE_SYSTEM_PROMPT = (
    "You are a strict hiring qualification auditor. Compare the job description against the "
    "candidate resume. Return valid JSON ONLY with keys: "
    '"mandatory_requirements" (list of {"requirement": str, "met": bool, "evidence_quote": str}), '
    '"dealbreakers" (list of str), "score" (integer 0-100), and '
    '"verdict" ("strong_match" | "stretch" | "reject"). '
    "Never mark strong_match if any mandatory requirement is unmet."
)


@dataclass(frozen=True)
class DeterministicEvaluation:
    """Outcome from Gate 2/3 deterministic filtering and scoring."""

    verdict: str
    gate_failed_at: str | None
    relevance_score: int
    ats_score: int
    matched_terms: list[str]
    missing_requirements: list[str]
    dealbreakers: list[str]


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize naive SQLite datetimes to UTC for safe comparison."""
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _term_present(text: str, term: str) -> bool:
    """Case-insensitive boundary-aware match for keywords and credentials."""
    escaped = re.escape(term.strip())
    if not escaped:
        return False
    pattern = re.compile(rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])", re.IGNORECASE)
    return bool(pattern.search(text))


def evaluate_hard_gates(
    job: CanonicalJob,
    filters: SearchPresetFilters,
    now: datetime | None = None,
) -> list[str]:
    """Run Gate 2 zero-tolerance deterministic constraint checks.

    Returns a list of dealbreaker explanations; an empty list means all hard gates passed.
    """
    dealbreakers: list[str] = []
    ref_now = _ensure_utc(now or datetime.now(UTC))

    if not job.is_active:
        dealbreakers.append("Job posting is no longer active.")

    ref_date = job.posted_at or job.last_seen_at
    if ref_date is not None:
        age_days = (ref_now - _ensure_utc(ref_date)).days
        if age_days > filters.freshness_days:
            dealbreakers.append(
                f"Posting age ({age_days}d) exceeds freshness limit ({filters.freshness_days}d)."
            )

    if filters.direct_only and job.is_agency:
        dealbreakers.append("Excluded staffing/recruiting agency posting (direct_only=true).")

    job_providers = {
        str(src.get("provider", "")).strip().lower()
        for src in (job.source_urls or [])
        if isinstance(src, dict) and src.get("provider")
    }
    if (
        not filters.include_global_remote_feeds
        and job_providers
        and job_providers.issubset(GLOBAL_REMOTE_TECH_PROVIDERS)
    ):
        dealbreakers.append(
            "Excluded global remote tech feed posting (include_global_remote_feeds=false)."
        )

    allowed_providers = {p.strip().lower() for p in filters.allowed_providers if p.strip()}
    if allowed_providers and job_providers and not (job_providers & allowed_providers):
        dealbreakers.append("Source provider is not in allowed_providers.")

    excluded_providers = {p.strip().lower() for p in filters.excluded_providers if p.strip()}
    if excluded_providers and job_providers and job_providers.issubset(excluded_providers):
        dealbreakers.append("Source provider is in excluded_providers.")

    if (
        filters.block_high_risk_scams
        and filters.min_trust_score is not None
        and job.trust_score is not None
        and job.trust_score < filters.min_trust_score
    ):
        flags_str = ", ".join(job.trust_flags) if job.trust_flags else "low trust"
        dealbreakers.append(
            f"Blocked by scam-rules trust threshold ({job.trust_score} < "
            f"{filters.min_trust_score}): {flags_str}."
        )

    company_lower = job.company.lower()
    if filters.included_companies and not any(
        inc.strip().lower() in company_lower for inc in filters.included_companies if inc.strip()
    ):
        dealbreakers.append(f"Company '{job.company}' is not in included_companies.")

    for excl_co in filters.excluded_companies:
        if excl_co.strip() and excl_co.strip().lower() in company_lower:
            dealbreakers.append(f"Company '{job.company}' matches excluded company '{excl_co}'.")

    title_lower = job.title.lower()
    for excl_title in filters.excluded_titles:
        if excl_title.strip() and excl_title.strip().lower() in title_lower:
            dealbreakers.append(f"Title '{job.title}' matches excluded title '{excl_title}'.")

    combined_text = f"{job.title} {job.description_text}"
    for excl_kw in filters.excluded_keywords:
        if excl_kw.strip() and _term_present(combined_text, excl_kw):
            dealbreakers.append(f"Contains excluded keyword '{excl_kw}'.")

    allowed_domains = {d.strip().lower() for d in filters.domains if d.strip()}
    if (
        allowed_domains
        and "all" not in allowed_domains
        and job.domain_category.lower() not in allowed_domains
    ):
        dealbreakers.append(
            f"Domain '{job.domain_category}' outside allowed domains {sorted(allowed_domains)}."
        )

    allowed_modes = {m.strip().lower() for m in filters.allowed_work_modes if m.strip()}
    job_mode = job.work_mode.lower()
    if allowed_modes and job_mode not in allowed_modes:
        dealbreakers.append(
            f"Work mode '{job.work_mode}' outside allowed modes {sorted(allowed_modes)}."
        )

    allowed_countries = {c.strip().lower() for c in filters.allowed_countries if c.strip()}
    if allowed_countries and job.country.lower() not in allowed_countries:
        dealbreakers.append(
            f"Country '{job.country}' outside allowed countries {sorted(allowed_countries)}."
        )

    allowed_cities = [c.strip().lower() for c in filters.allowed_cities if c.strip()]
    remote_exempt = job_mode == "remote" and (not allowed_modes or "remote" in allowed_modes)
    if allowed_cities and not remote_exempt:
        city_loc = f"{job.city} {job.location}".lower()
        if not any(city in city_loc for city in allowed_cities):
            dealbreakers.append(
                f"Location '{job.location or job.city}' outside allowed cities."
            )

    allowed_emp = {e.strip().lower() for e in filters.employment_types if e.strip()}
    if allowed_emp and job.employment_type.lower() not in allowed_emp:
        dealbreakers.append(
            f"Employment type '{job.employment_type}' not in {sorted(allowed_emp)}."
        )

    has_salary = job.salary_min is not None or job.salary_max is not None
    if not has_salary:
        if filters.undisclosed_salary_policy == "exclude":
            dealbreakers.append("Salary not disclosed (excluded by undisclosed_salary_policy).")
    elif filters.min_salary is not None:
        upper_bound = job.salary_max if job.salary_max is not None else job.salary_min
        if upper_bound is not None and upper_bound < filters.min_salary:
            dealbreakers.append(
                f"Disclosed salary ({upper_bound}) is below minimum ({filters.min_salary})."
            )

    return dealbreakers


def _compute_title_score(
    job: CanonicalJob,
    filters: SearchPresetFilters,
    profile: CandidateProfileData,
) -> int:
    """Compute 0-100 deterministic title alignment against preset and profile titles."""
    raw_targets = filters.target_titles or profile.target_titles
    targets = [normalize_title(t) for t in raw_targets if normalize_title(t)]
    if not targets:
        return 80 if job.domain_category in profile.domains else 55

    job_title = job.normalized_title or normalize_title(job.title)
    if any(target in job_title or job_title in target for target in targets):
        return 100

    job_tokens = set(job_title.split())
    best_overlap = 0.0
    for target in targets:
        target_tokens = {tok for tok in target.split() if len(tok) >= 2}
        if not target_tokens:
            continue
        overlap = len(job_tokens & target_tokens) / len(target_tokens)
        best_overlap = max(best_overlap, overlap)
    return round(best_overlap * 100)


def score_deterministic_fit(
    job: CanonicalJob,
    resume_text: str,
    profile: CandidateProfileData,
    filters: SearchPresetFilters,
    ats_weights: AtsWeightsConfig,
) -> DeterministicEvaluation:
    """Execute Gate 3 deterministic ATS + title + domain fit scoring."""
    jd_text = f"{job.title}\n{job.description_text}"
    ats = score_resume_against_jd(
        resume_text=resume_text,
        profile=profile,
        jd_text=jd_text,
        weights=ats_weights,
        required_terms=filters.must_have_keywords or None,
        preferred_terms=filters.nice_to_have_keywords or None,
    )

    title_score = _compute_title_score(job, filters, profile)
    domain_score = 100 if (not profile.domains or job.domain_category in profile.domains) else 25
    relevance = round(0.65 * ats.overall_score + 0.25 * title_score + 0.10 * domain_score)

    has_salary = job.salary_min is not None or job.salary_max is not None
    if not has_salary and filters.undisclosed_salary_policy == "penalize":
        relevance = max(0, relevance - UNDISCLOSED_SALARY_PENALTY)

    missing = list(ats.missing_required_keywords)
    combined_resume = " ".join(
        [resume_text, " ".join(profile.skills), " ".join(profile.credentials)]
    )
    for kw in filters.must_have_keywords:
        if kw.strip() and not _term_present(combined_resume, kw) and kw not in missing:
            missing.append(kw)

    threshold = filters.strong_match_threshold
    if len(missing) >= 2:
        verdict = "reject"
        gate_failed = "gate_3_missing_requirements"
    elif len(missing) == 1:
        verdict = "stretch"
        gate_failed = None
    elif relevance >= threshold:
        verdict = "strong_match"
        gate_failed = None
    elif relevance >= max(50, threshold - 15):
        verdict = "stretch"
        gate_failed = None
    else:
        verdict = "reject"
        gate_failed = "gate_3_low_relevance"

    return DeterministicEvaluation(
        verdict=verdict,
        gate_failed_at=gate_failed,
        relevance_score=relevance,
        ats_score=ats.overall_score,
        matched_terms=ats.matched_keywords,
        missing_requirements=missing,
        dealbreakers=[],
    )


async def judge_candidate_with_llm(
    *,
    job: CanonicalJob,
    resume_text: str,
    profile: CandidateProfileData,
    filters: SearchPresetFilters,
    det_eval: DeterministicEvaluation,
    router: FreeTierLlmRouter,
) -> tuple[DeterministicEvaluation, str | None]:
    """Run Gate 4 strict requirement verification via free-tier LLM router with post-guard."""
    user_payload = {
        "job_title": job.title,
        "company": job.company,
        "location": job.location,
        "work_mode": job.work_mode,
        "job_description": job.description_text[:3500],
        "candidate_profile": profile.model_dump(mode="json"),
        "resume_excerpt": resume_text[:3500],
    }
    try:
        llm_res = await router.complete_chat(
            slot_name="judge",
            system_prompt=JUDGE_SYSTEM_PROMPT,
            user_prompt=json.dumps(user_payload),
            expect_json=True,
        )
    except LlmRouterError:
        return det_eval, None

    parsed = llm_res.parsed_json or {}
    raw_reqs = parsed.get("mandatory_requirements") or []
    raw_dealbreakers = parsed.get("dealbreakers") or []
    raw_score = parsed.get("score")
    raw_verdict = str(parsed.get("verdict", det_eval.verdict)).strip().lower()

    matched_terms = list(det_eval.matched_terms)
    missing_reqs = list(det_eval.missing_requirements)
    dealbreakers = [str(d) for d in raw_dealbreakers if str(d).strip()]

    unmet_mandatory = 0
    if isinstance(raw_reqs, list):
        for item in raw_reqs:
            if not isinstance(item, dict):
                continue
            req_name = str(item.get("requirement", "")).strip()
            met = bool(item.get("met", False))
            if met and req_name and req_name not in matched_terms:
                matched_terms.append(req_name)
            elif not met and req_name:
                unmet_mandatory += 1
                if req_name not in missing_reqs:
                    missing_reqs.append(req_name)

    score = (
        max(0, min(100, int(raw_score)))
        if isinstance(raw_score, int | float)
        else det_eval.relevance_score
    )

    # Deterministic Post-Check Guard: LLM cannot certify strong_match with unmet requirements.
    if dealbreakers or unmet_mandatory >= 2 or len(missing_reqs) >= 2:
        final_verdict = "reject"
        gate_failed = "gate_4_llm_judge"
    elif unmet_mandatory == 1 or len(missing_reqs) == 1 or score < filters.strong_match_threshold:
        stretch_floor = max(50, filters.strong_match_threshold - 15)
        final_verdict = "stretch" if score >= stretch_floor else "reject"
        gate_failed = "gate_4_llm_judge" if final_verdict == "reject" else None
    elif raw_verdict == "strong_match":
        final_verdict = "strong_match"
        gate_failed = None
    else:
        final_verdict = raw_verdict if raw_verdict in {"stretch", "reject"} else "stretch"
        gate_failed = "gate_4_llm_judge" if final_verdict == "reject" else None

    return (
        DeterministicEvaluation(
            verdict=final_verdict,
            gate_failed_at=gate_failed,
            relevance_score=score,
            ats_score=det_eval.ats_score,
            matched_terms=matched_terms,
            missing_requirements=missing_reqs,
            dealbreakers=dealbreakers,
        ),
        llm_res.provider,
    )


async def evaluate_jobs_for_preset(
    db: AsyncSession,
    settings: Settings,
    *,
    user_id: uuid.UUID,
    preset: SearchPreset,
    resume: Resume,
    profile_row: CandidateProfile,
    max_llm_judgements: int = 25,
    llm_router: FreeTierLlmRouter | None = None,
) -> EvaluateRunResponse:
    """Evaluate active canonical jobs through Gate 2 -> Gate 3 -> bounded Gate 4."""
    filters = SearchPresetFilters.model_validate(preset.filters_json)
    profile_data = CandidateProfileData.model_validate(profile_row.profile_json)
    ats_weights = settings.yaml.scoring.ats_weights
    router = llm_router or FreeTierLlmRouter(settings)
    llm_enabled = (
        filters.use_llm_judge
        and max_llm_judgements > 0
        and router.is_any_provider_configured()
    )

    jobs = (
        await db.execute(
            select(CanonicalJob)
            .where(CanonicalJob.is_active.is_(True))
            .order_by(CanonicalJob.last_seen_at.desc())
        )
    ).scalars().all()

    gate3_candidates: list[tuple[CanonicalJob, DeterministicEvaluation]] = []
    final_evals: dict[uuid.UUID, DeterministicEvaluation] = {}
    now = datetime.now(UTC)

    for job in jobs:
        dealbreakers = evaluate_hard_gates(job, filters, now=now)
        det_eval = score_deterministic_fit(
            job=job,
            resume_text=resume.raw_text,
            profile=profile_data,
            filters=filters,
            ats_weights=ats_weights,
        )
        if dealbreakers:
            # Keep hard-gate rejection authoritative while preserving real REL/ATS telemetry.
            final_evals[job.id] = DeterministicEvaluation(
                verdict="reject",
                gate_failed_at="gate_2_deterministic",
                relevance_score=det_eval.relevance_score,
                ats_score=det_eval.ats_score,
                matched_terms=det_eval.matched_terms,
                missing_requirements=det_eval.missing_requirements,
                dealbreakers=dealbreakers,
            )
            continue

        final_evals[job.id] = det_eval
        if det_eval.verdict in {"strong_match", "stretch"}:
            gate3_candidates.append((job, det_eval))

    llm_judged_count = 0
    providers_used: list[str] = []
    if llm_enabled and gate3_candidates:
        gate3_candidates.sort(key=lambda pair: pair[1].relevance_score, reverse=True)
        for job, det_eval in gate3_candidates[:max_llm_judgements]:
            judged_eval, provider_name = await judge_candidate_with_llm(
                job=job,
                resume_text=resume.raw_text,
                profile=profile_data,
                filters=filters,
                det_eval=det_eval,
                router=router,
            )
            final_evals[job.id] = judged_eval
            if provider_name is not None:
                llm_judged_count += 1
                if provider_name not in providers_used:
                    providers_used.append(provider_name)

    strong_count = 0
    stretch_count = 0
    reject_count = 0

    for job in jobs:
        outcome = final_evals[job.id]
        if outcome.verdict == "strong_match":
            strong_count += 1
        elif outcome.verdict == "stretch":
            stretch_count += 1
        else:
            reject_count += 1

        existing = (
            await db.execute(
                select(JobEvaluation).where(
                    JobEvaluation.user_id == user_id,
                    JobEvaluation.preset_id == preset.id,
                    JobEvaluation.profile_id == profile_row.id,
                    JobEvaluation.canonical_job_id == job.id,
                )
            )
        ).scalar_one_or_none()

        if existing is None:
            db.add(
                JobEvaluation(
                    user_id=user_id,
                    preset_id=preset.id,
                    profile_id=profile_row.id,
                    canonical_job_id=job.id,
                    verdict=outcome.verdict,
                    gate_failed_at=outcome.gate_failed_at,
                    relevance_score=outcome.relevance_score,
                    ats_score=outcome.ats_score,
                    matched_terms=outcome.matched_terms,
                    missing_requirements=outcome.missing_requirements,
                    dealbreakers=outcome.dealbreakers,
                    evaluated_at=now,
                )
            )
        else:
            existing.verdict = outcome.verdict
            existing.gate_failed_at = outcome.gate_failed_at
            existing.relevance_score = outcome.relevance_score
            existing.ats_score = outcome.ats_score
            existing.matched_terms = outcome.matched_terms
            existing.missing_requirements = outcome.missing_requirements
            existing.dealbreakers = outcome.dealbreakers
            existing.evaluated_at = now

    await db.commit()
    return EvaluateRunResponse(
        evaluated_count=len(jobs),
        strong_match_count=strong_count,
        stretch_count=stretch_count,
        reject_count=reject_count,
        llm_judged_count=llm_judged_count,
        llm_providers_used=providers_used,
    )
