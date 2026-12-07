"""Gold-set precision benchmark runner for JobRadar Gate 2/3 evaluation.

Purpose: Evaluates labeled multi-domain India + global remote resume-job pairs and
enforces zero hard-constraint leaks and zero mandatory-requirement leaks in strong_match.
Inputs: Path to gold JSON dataset (defaults to evals/datasets/gold_v1.json).
Outputs: PrecisionReport dataclass and CLI summary table (exit code 1 on leak failure).
Architecture role: Reproducible offline precision harness defined in TESTS-INSTRUCTIONS.md.
"""

from __future__ import annotations

import json
import sys
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

# Allow direct CLI execution (`python evals/run_precision_eval.py`) without installing evals.
REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import AtsWeightsConfig  # noqa: E402
from app.models.job import CanonicalJob  # noqa: E402
from app.providers.normalization import compute_dedup_fingerprint, normalize_title  # noqa: E402
from app.schemas.matching import SearchPresetFilters  # noqa: E402
from app.services.matcher import evaluate_hard_gates, score_deterministic_fit  # noqa: E402
from app.services.resume_parser import parse_candidate_profile  # noqa: E402

DEFAULT_DATASET_PATH = REPO_ROOT / "evals" / "datasets" / "gold_v1.json"


@dataclass(frozen=True)
class CaseResult:
    """Single gold-case evaluation result."""

    case_id: str
    expected_verdict: str
    predicted_verdict: str
    expected_hard_fail: bool
    actual_hard_fail: bool
    relevance_score: int
    ats_score: int
    passed: bool


@dataclass(frozen=True)
class PrecisionReport:
    """Aggregate benchmark metrics across the frozen gold dataset."""

    total_cases: int
    exact_verdict_matches: int
    strong_match_predicted: int
    strong_match_true_positives: int
    precision_at_strong_match: float
    recall_at_strong_match: float
    hard_constraint_leak_rate: float
    mandatory_requirement_leak_rate: float
    case_results: list[CaseResult]


def _build_canonical_job(job_dict: dict[str, Any]) -> CanonicalJob:
    """Build an in-memory CanonicalJob instance from a gold dataset fixture."""
    now = datetime.now(UTC)
    company = str(job_dict["company"])
    title = str(job_dict["title"])
    location = str(job_dict.get("location", ""))
    return CanonicalJob(
        id=uuid.uuid4(),
        dedup_fingerprint=compute_dedup_fingerprint(company, title, location),
        canonical_url="https://eval.jobradar.local/job",
        source_urls=[],
        company=company,
        title=title,
        normalized_title=normalize_title(title),
        domain_category=str(job_dict.get("domain_category", "general")),
        location=location,
        country=str(job_dict.get("country", "")),
        state_region=str(job_dict.get("state_region", "")),
        city=str(job_dict.get("city", "")),
        work_mode=str(job_dict.get("work_mode", "unspecified")),
        salary_min=job_dict.get("salary_min"),
        salary_max=job_dict.get("salary_max"),
        salary_currency=job_dict.get("salary_currency"),
        employment_type=str(job_dict.get("employment_type", "full_time")),
        seniority="unspecified",
        description_text=str(job_dict["description_text"]),
        is_agency=bool(job_dict.get("is_agency", False)),
        is_active=True,
        trust_score=None,
        trust_flags=[],
        posted_at=now,
        last_seen_at=now,
    )


def evaluate_dataset(dataset_path: Path = DEFAULT_DATASET_PATH) -> PrecisionReport:
    """Run deterministic Gate 2 + Gate 3 matching over all labeled gold cases."""
    cases = json.loads(dataset_path.read_text(encoding="utf-8"))
    weights = AtsWeightsConfig()
    now = datetime.now(UTC)

    results: list[CaseResult] = []
    strong_predicted = 0
    strong_tp = 0
    strong_expected_total = 0
    hard_fail_total = 0
    hard_constraint_leaks = 0
    mandatory_leaks = 0
    exact_matches = 0

    for item in cases:
        case_id = str(item["case_id"])
        resume_text = str(item["resume_text"])
        filters = SearchPresetFilters.model_validate(item["preset_filters"])
        job = _build_canonical_job(item["job"])
        expected_verdict = str(item["expected_verdict"])
        expected_hard_fail = bool(item["expected_hard_fail"])

        if expected_verdict == "strong_match":
            strong_expected_total += 1
        if expected_hard_fail:
            hard_fail_total += 1

        profile = parse_candidate_profile(resume_text)
        dealbreakers = evaluate_hard_gates(job, filters, now=now)
        actual_hard_fail = len(dealbreakers) > 0

        if actual_hard_fail:
            predicted_verdict = "reject"
            rel_score = 0
            ats_score = 0
            missing_reqs: list[str] = []
        else:
            det = score_deterministic_fit(
                job=job,
                resume_text=resume_text,
                profile=profile,
                filters=filters,
                ats_weights=weights,
            )
            predicted_verdict = det.verdict
            rel_score = det.relevance_score
            ats_score = det.ats_score
            missing_reqs = det.missing_requirements

        if predicted_verdict == expected_verdict:
            exact_matches += 1
        if predicted_verdict == "strong_match":
            strong_predicted += 1
            if expected_verdict == "strong_match":
                strong_tp += 1
            if expected_hard_fail:
                hard_constraint_leaks += 1
            if missing_reqs:
                mandatory_leaks += 1

        results.append(
            CaseResult(
                case_id=case_id,
                expected_verdict=expected_verdict,
                predicted_verdict=predicted_verdict,
                expected_hard_fail=expected_hard_fail,
                actual_hard_fail=actual_hard_fail,
                relevance_score=rel_score,
                ats_score=ats_score,
                passed=(predicted_verdict == expected_verdict),
            )
        )

    precision = (strong_tp / strong_predicted) if strong_predicted else 1.0
    recall = (strong_tp / strong_expected_total) if strong_expected_total else 1.0
    hc_leak_rate = (hard_constraint_leaks / hard_fail_total) if hard_fail_total else 0.0
    mand_leak_rate = (mandatory_leaks / strong_predicted) if strong_predicted else 0.0

    return PrecisionReport(
        total_cases=len(cases),
        exact_verdict_matches=exact_matches,
        strong_match_predicted=strong_predicted,
        strong_match_true_positives=strong_tp,
        precision_at_strong_match=round(precision, 4),
        recall_at_strong_match=round(recall, 4),
        hard_constraint_leak_rate=round(hc_leak_rate, 4),
        mandatory_requirement_leak_rate=round(mand_leak_rate, 4),
        case_results=results,
    )


def main() -> int:
    """CLI entrypoint printing gold-set precision summary and enforcing zero-leak gates."""
    report = evaluate_dataset()
    for case in report.case_results:
        status_tag = "PASS" if case.passed else "FAIL"
        print(
            f"[{status_tag}] {case.case_id:<40} expected={case.expected_verdict:<12} "
            f"predicted={case.predicted_verdict:<12} rel={case.relevance_score:3d} "
            f"ats={case.ats_score:3d}"
        )
    print(
        f"\nSUMMARY: cases={report.total_cases} exact={report.exact_verdict_matches} "
        f"Precision@StrongMatch={report.precision_at_strong_match:.2f} "
        f"Recall@StrongMatch={report.recall_at_strong_match:.2f} "
        f"HardConstraintLeak={report.hard_constraint_leak_rate:.2f} "
        f"MandatoryReqLeak={report.mandatory_requirement_leak_rate:.2f}"
    )
    if report.hard_constraint_leak_rate > 0.0 or report.mandatory_requirement_leak_rate > 0.0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
