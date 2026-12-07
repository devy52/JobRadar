"""Pluggable trust-scoring interface for Build 1 -> Build 2 Scam-Rules & JobShield.

Purpose: Defines BaseTrustScorer contract so ingestion and feed components integrate cleanly
with Build 2 deterministic scam-rules and companion JobShield service without rewrites.
Inputs: Job title, company, URL, description, and optional contact/domain metadata.
Outputs: TrustAssessment(trust_score, flags, scorer_name).
Architecture role: Build 1 extension boundary (NoOpTrustScorer active in Build 1).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass(frozen=True)
class TrustJobInput:
    """Minimal job payload inspected by trust scorers."""

    title: str
    company: str
    canonical_url: str
    description_text: str
    provider_name: str = ""
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None


@dataclass(frozen=True)
class TrustAssessment:
    """Outcome emitted by a trust-scoring implementation."""

    trust_score: float | None
    flags: list[str] = field(default_factory=list)
    scorer_name: str = "noop"


class BaseTrustScorer(ABC):
    """Abstract contract for Build 2 scam-rules and JobShield trust scorers."""

    name: str = "base"

    @abstractmethod
    async def score(self, job: TrustJobInput) -> TrustAssessment:
        """Evaluate trustworthiness of a job posting and return risk flags."""


class NoOpTrustScorer(BaseTrustScorer):
    """Build 1 placeholder scorer returning unverified status with zero ML/rules overhead."""

    name: str = "noop"

    async def score(self, job: TrustJobInput) -> TrustAssessment:
        """Return neutral unverified assessment for Build 1."""
        return TrustAssessment(trust_score=None, flags=[], scorer_name=self.name)


def get_trust_scorer(scorer_name: str) -> BaseTrustScorer:
    """Resolve configured trust scorer ('noop' or Phase 5 'scam_rules')."""
    normalized = scorer_name.strip().lower()
    if normalized == "noop":
        return NoOpTrustScorer()
    if normalized == "scam_rules":
        from app.services.scam_rules import DeterministicScamRulesScorer

        return DeterministicScamRulesScorer()
    raise ValueError(
        f"Trust scorer '{scorer_name}' is not available yet "
        "(Phase 6 will integrate companion JobShield)."
    )
