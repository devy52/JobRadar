"""Deterministic ATS compatibility scorer across all job domains.

Purpose: Evaluates a candidate's resume and parsed profile against a target job description
using transparent weighted subscores (keywords/credentials, sections, quantified impact,
and parseability/hygiene) with zero AI/ML black boxes.
Inputs: Raw resume text, CandidateProfileData, target JD text, term lists, AtsWeightsConfig.
Outputs: AtsScoreResponse with 0-100 score, matched/missing keywords, warnings, recommendations.
Architecture role: Powers /api/v1/resumes/{id}/ats-score and Gate 3 deterministic scoring.
"""

from __future__ import annotations

import re
from collections import Counter

from app.core.config import AtsWeightsConfig
from app.schemas.common import AtsScoreResponse, AtsSubscores, CandidateProfileData
from app.services.resume_parser import DOMAIN_SKILLS, EDUCATION_PATTERNS, term_present

STOPWORDS = frozenset({
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
    "from",
    "are",
    "you",
    "your",
    "will",
    "have",
    "has",
    "our",
    "all",
    "who",
    "can",
    "work",
    "role",
    "team",
    "job",
    "position",
    "candidate",
    "required",
    "preferred",
    "experience",
    "years",
    "ability",
    "skills",
    "strong",
    "good",
    "excellent",
    "responsibilities",
    "requirements",
    "qualifications",
    "looking",
    "must",
    "should",
    "including",
    "india",
    "remote",
    "hybrid",
    "onsite",
})

METRIC_PATTERN = re.compile(
    r"(?:\b\d+(?:\.\d+)?%|\b\d{1,3}(?:,\d{3})+\+?|\b\d+\+\s*(?:students|papers|publications|"
    r"employees|hires|clients|projects|users|crore|lakh|k)\b|(?:INR|Rs\.?|USD|\$|₹)\s*\d+)",
    re.IGNORECASE,
)

ALL_KNOWN_DOMAIN_TERMS: tuple[str, ...] = tuple(
    dict.fromkeys(
        [term for terms in DOMAIN_SKILLS.values() for term in terms] + list(EDUCATION_PATTERNS)
    )
)


def _term_in_text(text: str, term: str) -> bool:
    """Case-insensitive boundary-aware term match."""
    if not term.strip():
        return False
    return term_present(text, term)


def _extract_jd_terms(jd_text: str) -> tuple[list[str], list[str]]:
    """Extract canonical domain terms and salient keywords from JD when lists are omitted."""
    matched_domain_terms = [term for term in ALL_KNOWN_DOMAIN_TERMS if _term_in_text(jd_text, term)]

    tokens = re.findall(r"\b[a-zA-Z][a-zA-Z0-9.+#/-]{2,}\b", jd_text.lower())
    counts = Counter(tok for tok in tokens if tok not in STOPWORDS and len(tok) >= 3)
    top_tokens = [word for word, _ in counts.most_common(12)]

    required: list[str] = list(dict.fromkeys(matched_domain_terms))
    preferred: list[str] = []
    lowered_req = {item.lower() for item in required}
    for tok in top_tokens:
        if tok.lower() not in lowered_req:
            preferred.append(tok)
    if not required and preferred:
        required = preferred[:6]
        preferred = preferred[6:]
    return required, preferred


def score_resume_against_jd(
    resume_text: str,
    profile: CandidateProfileData,
    jd_text: str,
    weights: AtsWeightsConfig,
    required_terms: list[str] | None = None,
    preferred_terms: list[str] | None = None,
) -> AtsScoreResponse:
    """Compute transparent deterministic ATS compatibility score (0-100)."""
    inferred_req, inferred_pref = _extract_jd_terms(jd_text)
    req_list = list(dict.fromkeys(t.strip() for t in (required_terms or inferred_req) if t.strip()))
    pref_list = list(
        dict.fromkeys(t.strip() for t in (preferred_terms or inferred_pref) if t.strip())
    )

    combined_resume_text = " ".join(
        [
            resume_text,
            " ".join(profile.skills),
            " ".join(profile.credentials),
            " ".join(profile.education),
            " ".join(profile.target_titles),
        ]
    )

    matched_keywords: list[str] = []
    missing_required: list[str] = []
    missing_preferred: list[str] = []

    for term in req_list:
        if _term_in_text(combined_resume_text, term):
            matched_keywords.append(term)
        else:
            missing_required.append(term)

    for term in pref_list:
        if _term_in_text(combined_resume_text, term):
            if term not in matched_keywords:
                matched_keywords.append(term)
        else:
            missing_preferred.append(term)

    total_weight = len(req_list) * 2.0 + len(pref_list) * 1.0
    if total_weight == 0:
        keyword_score = 100
    else:
        earned_weight = (len(req_list) - len(missing_required)) * 2.0 + (
            len(pref_list) - len(missing_preferred)
        ) * 1.0
        keyword_score = round((earned_weight / total_weight) * 100)

    # Section completeness (Experience, Education, Skills/Publications, Summary)
    sections = set(profile.sections_detected)
    section_hits = 0
    if "experience" in sections:
        section_hits += 1
    if "education" in sections:
        section_hits += 1
    if "skills" in sections or "publications" in sections:
        section_hits += 1
    if "summary" in sections:
        section_hits += 1
    section_score = round((section_hits / 4) * 100)

    # Quantified impact signals
    metric_hits = len(METRIC_PATTERN.findall(resume_text))
    impact_score = min(100, metric_hits * 25)

    # Formatting & parseability hygiene
    word_count = len(resume_text.split())
    warnings: list[str] = []
    hygiene_score = 100
    if word_count < 150:
        hygiene_score -= 35
        warnings.append("Resume is very short (< 150 words); add concrete role responsibilities.")
    elif word_count > 1600:
        hygiene_score -= 20
        warnings.append("Resume exceeds 1,600 words; consider trimming older non-relevant detail.")
    if not profile.has_contact_email:
        hygiene_score -= 25
        warnings.append("No email address detected in extracted resume text.")
    if not profile.has_contact_phone:
        hygiene_score -= 10
        warnings.append("No phone number detected in extracted resume text.")
    hygiene_score = max(0, hygiene_score)

    overall = round(
        keyword_score * weights.keywords
        + section_score * weights.sections
        + impact_score * weights.impact
        + hygiene_score * weights.hygiene
    )
    overall = max(0, min(100, overall))

    grade: str
    if overall >= 75:
        grade = "strong"
    elif overall >= 50:
        grade = "moderate"
    else:
        grade = "weak"

    recommendations: list[str] = []
    if missing_required:
        recommendations.append(
            "Verify and highlight missing required JD terms if you hold them: "
            + ", ".join(missing_required[:6])
        )
    if missing_preferred:
        recommendations.append(
            "Consider adding relevant experience with preferred terms: "
            + ", ".join(missing_preferred[:5])
        )
    if impact_score < 50:
        recommendations.append(
            "Add quantified outcomes (percentages, class/team sizes, revenue, or SLA improvements)."
        )
    if section_score < 75:
        recommendations.append(
            "Use clear standard headings (Summary, Experience, Education, Skills/Publications)."
        )

    return AtsScoreResponse(
        overall_score=overall,
        grade=grade,  # type: ignore[arg-type]
        subscores=AtsSubscores(
            keywords=keyword_score,
            sections=section_score,
            impact=impact_score,
            hygiene=hygiene_score,
        ),
        matched_keywords=matched_keywords,
        missing_required_keywords=missing_required,
        missing_preferred_keywords=missing_preferred,
        formatting_warnings=warnings,
        recommendations=recommendations,
    )
