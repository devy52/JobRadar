"""Tests for Phase 5 deterministic scam-rules engine (zero AI/ML)."""

from __future__ import annotations

import httpx
import respx
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.models.job import CanonicalJob
from app.services.scam_rules import DeterministicScamRulesScorer, classify_trust_tier
from app.services.trust import TrustJobInput
from tests.conftest import make_test_settings, sign_in_local_user


async def test_legitimate_multi_domain_postings_score_100() -> None:
    """Verify legitimate India Academia, HR, Teacher, and Global Remote jobs pass cleanly."""
    scorer = DeterministicScamRulesScorer()
    samples = [
        TrustJobInput(
            title="Assistant Professor - Economics",
            company="Delhi University",
            canonical_url="https://du.ac.in/careers/econ-prof",
            description_text=(
                "Applications invited for Assistant Professor in Economics. "
                "PhD and UGC NET required. Send CV to registrar@du.ac.in."
            ),
            salary_min=850000,
            salary_max=1200000,
            salary_currency="INR",
        ),
        TrustJobInput(
            title="HR Manager",
            company="FinServe India",
            canonical_url="https://finserve.in/careers/hr-manager",
            description_text=(
                "Lead HRBP, Payroll, Statutory Compliance, and POSH across our Bengaluru office. "
                "Official recruitment portal only."
            ),
            salary_min=1400000,
            salary_max=1800000,
            salary_currency="INR",
        ),
        TrustJobInput(
            title="Full-Stack Engineer",
            company="GlobalAsync Labs",
            canonical_url="https://boards.greenhouse.io/globalasync/jobs/42",
            description_text=(
                "Remote Full-Stack Engineer building Python, FastAPI, PostgreSQL, and React apps."
            ),
            salary_min=90000,
            salary_max=120000,
            salary_currency="USD",
        ),
    ]

    for item in samples:
        res = await scorer.score(item)
        assert res.trust_score == 100.0
        assert res.flags == []
        assert classify_trust_tier(res.trust_score) == "verified_high"


async def test_scam_patterns_trigger_deterministic_penalties_and_flags() -> None:
    """Verify fee scams, WhatsApp/shorteners, task scams, ID harvesting, and outliers fail."""
    scorer = DeterministicScamRulesScorer()

    fee_scam = await scorer.score(
        TrustJobInput(
            title="Data Entry Executive",
            company="Unknown Employer",
            canonical_url="https://bit.ly/fake-apply",
            description_text=(
                "Urgent hiring! Pay registration fee of INR 999 via UPI before onboarding. "
                "Contact hr.quickjobs@gmail.com or message on Telegram t.me/fakehr."
            ),
        )
    )
    assert fee_scam.trust_score is not None and fee_scam.trust_score < 50.0
    assert classify_trust_tier(fee_scam.trust_score) == "high_risk"
    assert "upfront_fee_or_deposit" in fee_scam.flags
    assert "whatsapp_telegram_only_hiring" in fee_scam.flags
    assert "suspicious_apply_url" in fee_scam.flags
    assert "personal_free_email_contact" in fee_scam.flags
    assert "vague_employer_with_urgency" in fee_scam.flags

    task_scam = await scorer.score(
        TrustJobInput(
            title="Part Time Typing Job",
            company="FastEarn Services",
            canonical_url="https://fastearn.example/join",
            description_text=(
                "Earn daily with guaranteed income and no interview required! "
                "50,000 per week with no experience. Send your Aadhaar card and PAN card."
            ),
        )
    )
    assert task_scam.trust_score is not None and task_scam.trust_score < 50.0
    assert "work_from_home_task_scam" in task_scam.flags
    assert "crypto_or_sensitive_id_harvesting" in task_scam.flags
    assert "unrealistic_salary_outlier" in task_scam.flags


@respx.mock
async def test_ingestion_persists_scam_scores_and_gate2_blocks_high_risk_jobs(
    test_app: tuple[FastAPI, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify ingested scam jobs are scored, blocked at Gate 2, and rescoreable via API."""
    app, session_factory, _ = test_app
    settings = make_test_settings(jooble_api_key="joo-key")
    app.dependency_overrides[get_settings] = lambda: settings

    respx.post("https://jooble.org/api/joo-key").mock(
        return_value=httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": "legit-1",
                        "title": "Assistant Professor - Economics",
                        "company": "Delhi University",
                        "location": "New Delhi, India",
                        "snippet": (
                            "Assistant Professor in New Delhi requiring PhD, UGC NET, "
                            "Curriculum Design, and NAAC documentation."
                        ),
                        "link": "https://du.ac.in/jobs/econ-1",
                    },
                    {
                        "id": "scam-1",
                        "title": "Assistant Professor - Urgent Online",
                        "company": "Confidential",
                        "location": "New Delhi, India",
                        "snippet": (
                            "Urgent hiring! PhD and UGC NET Curriculum Design role. "
                            "Pay registration fee via Paytm and WhatsApp only at wa.me/9100000000 "
                            "or email scammer@gmail.com."
                        ),
                        "link": "https://bit.ly/scam-faculty",
                    },
                ]
            },
        )
    )

    client = await sign_in_local_user(
        app,
        settings,
        email="scamtest@example.edu",
        name="Scam Tester",
    )
    try:
        resume_bytes = (
            b"Dr. Meera Iyer | meera@example.edu | +91-9811122233 | New Delhi\n"
            b"Summary\nAssistant Professor with 6 years of experience.\n"
            b"Experience\nAssistant Professor (2020 - Present), taught 180+ students, +18%.\n"
            b"Education\nPhD Economics, UGC NET\n"
            b"Skills\nAssistant Professor, PhD, UGC NET, Curriculum Design, NAAC\n"
        )
        await client.post(
            "/api/v1/resumes/upload",
            files={"file": ("meera.txt", resume_bytes, "text/plain")},
        )

        ingest_resp = await client.post(
            "/api/v1/providers/ingest",
            json={"country": "in", "providers": ["jooble"]},
        )
        assert ingest_resp.status_code == 200
        assert ingest_resp.json()["total_inserted"] == 2

        async with session_factory() as session:
            jobs = (await session.execute(select(CanonicalJob))).scalars().all()
            legit = next(j for j in jobs if j.company == "Delhi University")
            scam = next(j for j in jobs if j.company == "Confidential")
            assert legit.trust_score == 100.0
            assert legit.trust_flags == []
            assert scam.trust_score == 0.0
            assert "upfront_fee_or_deposit" in scam.trust_flags

        preset_resp = await client.post(
            "/api/v1/presets",
            json={
                "name": "Safe Faculty Search",
                "is_default": True,
                "filters": {
                    "domains": ["education_academia"],
                    "block_high_risk_scams": True,
                    "min_trust_score": 50.0,
                    "use_llm_judge": False,
                },
            },
        )
        preset_id = preset_resp.json()["id"]

        eval_resp = (
            await client.post("/api/v1/jobs/evaluate", json={"preset_id": preset_id})
        ).json()
        assert eval_resp["evaluated_count"] == 2
        assert eval_resp["strong_match_count"] == 1
        assert eval_resp["reject_count"] == 1

        reject_feed = (
            await client.get(
                "/api/v1/jobs",
                params={"preset_id": preset_id, "verdict": "reject"},
            )
        ).json()
        assert reject_feed["items"][0]["evaluation"]["gate_failed_at"] == "gate_2_deterministic"
        dealbreaker_text = reject_feed["items"][0]["evaluation"]["dealbreakers"][0]
        assert "scam-rules trust threshold" in dealbreaker_text

        # Rescore endpoint updates active jobs cleanly
        rescore = await client.post("/api/v1/jobs/rescore-trust")
        assert rescore.status_code == 200
        assert rescore.json() == {"rescored_count": 2, "high_risk_count": 1, "scorer": "scam_rules"}
    finally:
        await client.aclose()
