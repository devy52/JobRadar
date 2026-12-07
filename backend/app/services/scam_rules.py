"""Deterministic scam-rules engine for filtering fake and predatory job postings.

Purpose: Evaluates canonical job postings using transparent, zero-ML rule-based heuristics
covering India and global remote scam patterns (upfront fees, WhatsApp/Telegram traps,
URL shorteners, free webmail contacts, task scams, ID harvesting, and salary outliers).
Inputs: TrustJobInput containing title, company, URL, description, and optional salary.
Outputs: TrustAssessment with 0-100 score and explicit triggered rule flags.
Architecture role: Phase 5 BaseTrustScorer implementation (ML classifier permanently dropped).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlparse

from app.services.trust import BaseTrustScorer, TrustAssessment, TrustJobInput

MAX_TRUST_SCORE = 100.0
MIN_TRUST_SCORE = 0.0
MIN_PLAUSIBLE_DESCRIPTION_CHARS = 50
MAX_REALISTIC_INR_SALARY = 50_000_000.0
MAX_REALISTIC_USD_SALARY = 1_500_000.0

SHORTENER_DOMAINS = frozenset({
    "bit.ly",
    "tinyurl.com",
    "rb.gy",
    "is.gd",
    "t.co",
    "goo.gl",
    "forms.gle",
    "wa.me",
    "t.me",
})

FREE_WEBMAIL_DOMAINS = (
    "gmail.com",
    "yahoo.com",
    "hotmail.com",
    "outlook.com",
    "rediffmail.com",
    "protonmail.com",
)

VAGUE_COMPANY_NAMES = frozenset({
    "unknown employer",
    "confidential",
    "direct client",
    "private company",
    "hiring company",
})


@dataclass(frozen=True)
class ScamRule:
    """Single deterministic scam-detection rule."""

    flag: str
    penalty: float
    pattern: re.Pattern[str]


REGEX_RULES: tuple[ScamRule, ...] = (
    ScamRule(
        flag="upfront_fee_or_deposit",
        penalty=55.0,
        pattern=re.compile(
            r"\b(?:registration\s+fee|security\s+deposit|refundable\s+deposit|"
            r"processing\s+fee|training\s+fee|pay\s+to\s+apply|pay\s+via\s+"
            r"(?:upi|paytm|google\s*pay|gpay|phonepe)|send\s+money|"
            r"buy\s+your\s+own\s+equipment)\b",
            re.IGNORECASE,
        ),
    ),
    ScamRule(
        flag="work_from_home_task_scam",
        penalty=45.0,
        pattern=re.compile(
            r"\b(?:earn\s+daily|weekly\s+payout|daily\s+payment|copy\s+paste\s+job|"
            r"part\s+time\s+typing\s+job|guaranteed\s+income|no\s+interview\s+required|"
            r"instant\s+joining|like\s+and\s+subscribe)\b",
            re.IGNORECASE,
        ),
    ),
    ScamRule(
        flag="crypto_or_sensitive_id_harvesting",
        penalty=40.0,
        pattern=re.compile(
            r"\b(?:send\s+(?:your\s+)?(?:aadhaar|aadhar|pan\s+card|bank\s+account|cvv|otp)|"
            r"(?:aadhaar|aadhar)\s+card\s+required\s+before\s+interview|"
            r"usdt\s+wallet|crypto\s+wallet\s+deposit)\b",
            re.IGNORECASE,
        ),
    ),
    ScamRule(
        flag="whatsapp_telegram_only_hiring",
        penalty=35.0,
        pattern=re.compile(
            r"(?:\b(?:whatsapp\s+only|message\s+on\s+telegram|dm\s+on\s+telegram|"
            r"text\s+on\s+whatsapp|contact\s+on\s+whatsapp\s+only)\b|"
            r"(?:wa\.me/|t\.me/))",
            re.IGNORECASE,
        ),
    ),
    ScamRule(
        flag="unrealistic_salary_outlier",
        penalty=25.0,
        pattern=re.compile(
            r"(?:\b\d[\d,]*\s*(?:per\s+week|/week|weekly)\b.*\bno\s+experience\b|"
            r"\b(?:50,000|1\s+lakh)\s*(?:per\s+week|/week|daily)\b|"
            r"\$\s*5,?000\s*/\s*week)",
            re.IGNORECASE,
        ),
    ),
)

URGENCY_PATTERN = re.compile(
    r"\b(?:urgent\s+hiring|limited\s+seats|apply\s+immediately|join\s+today)\b",
    re.IGNORECASE,
)

EMAIL_DOMAIN_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
URL_PATTERN = re.compile(r"https?://([A-Za-z0-9.-]+)", re.IGNORECASE)


def classify_trust_tier(
    trust_score: float | None,
) -> Literal["verified_high", "caution", "high_risk", "unverified"]:
    """Map numeric trust score to a clear UI risk tier."""
    if trust_score is None:
        return "unverified"
    if trust_score >= 80.0:
        return "verified_high"
    if trust_score >= 50.0:
        return "caution"
    return "high_risk"


class DeterministicScamRulesScorer(BaseTrustScorer):
    """Rule-based deterministic scam scorer (zero AI/ML)."""

    name: str = "scam_rules"

    async def score(self, job: TrustJobInput) -> TrustAssessment:
        """Score a job posting deterministically from transparent scam heuristics."""
        combined = f"{job.title}\n{job.description_text}"
        score = MAX_TRUST_SCORE
        flags: list[str] = []

        for rule in REGEX_RULES:
            if rule.pattern.search(combined):
                score -= rule.penalty
                flags.append(rule.flag)

        # URL shortener / messenger-link check on canonical URL and body URLs
        hosts_to_check: list[str] = []
        if job.canonical_url:
            parsed_host = urlparse(job.canonical_url).netloc.lower()
            if parsed_host:
                hosts_to_check.append(parsed_host)
        for match in URL_PATTERN.finditer(combined):
            hosts_to_check.append(match.group(1).lower())

        if any(
            host == dom or host.endswith(f".{dom}")
            for host in hosts_to_check
            for dom in SHORTENER_DOMAINS
        ):
            score -= 30.0
            flags.append("suspicious_apply_url")

        # Personal webmail contact check when a named employer is listed
        email_domains = {m.group(1).lower() for m in EMAIL_DOMAIN_PATTERN.finditer(combined)}
        if email_domains & set(FREE_WEBMAIL_DOMAINS):
            score -= 25.0
            flags.append("personal_free_email_contact")

        # Extreme disclosed salary outlier check
        if (
            "unrealistic_salary_outlier" not in flags
            and job.salary_max is not None
            and (
                (job.salary_currency == "INR" and job.salary_max > MAX_REALISTIC_INR_SALARY)
                or (job.salary_currency == "USD" and job.salary_max > MAX_REALISTIC_USD_SALARY)
            )
        ):
            score -= 25.0
            flags.append("unrealistic_salary_outlier")

        # Vague employer paired with urgency or ultra-short description
        company_norm = job.company.strip().lower()
        if (
            company_norm in VAGUE_COMPANY_NAMES or not company_norm
        ) and (
            URGENCY_PATTERN.search(combined)
            or len(job.description_text.strip()) < MIN_PLAUSIBLE_DESCRIPTION_CHARS
        ):
            score -= 15.0
            flags.append("vague_employer_with_urgency")

        clamped = max(MIN_TRUST_SCORE, min(MAX_TRUST_SCORE, round(score, 1)))
        return TrustAssessment(trust_score=clamped, flags=flags, scorer_name=self.name)
