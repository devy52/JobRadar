"""Tests for SearchPresets, Gate 2-4 precision matching, scrollable feed API, and evals."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import httpx
import respx
from evals.run_precision_eval import evaluate_dataset
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.models.job import CanonicalJob
from app.providers.normalization import compute_dedup_fingerprint
from app.schemas.matching import SearchPresetFilters
from app.services.matcher import evaluate_hard_gates
from tests.conftest import make_test_settings, sign_in_local_user


async def _seed_sample_jobs(session_factory: async_sessionmaker[AsyncSession]) -> None:
    """Insert multi-domain India + Global Remote jobs for matching and feed tests."""
    now = datetime.now(UTC)
    jobs = [
        CanonicalJob(
            dedup_fingerprint=compute_dedup_fingerprint(
                "Indraprastha Univ", "Assistant Professor - Economics", "New Delhi"
            ),
            canonical_url="https://ipu.example.edu.in/jobs/econ-1",
            source_urls=[{"provider": "india_rss", "url": "https://ipu.example.edu.in/jobs/econ-1"}],
            company="Indraprastha Univ",
            title="Assistant Professor - Economics",
            normalized_title="assistant professor economics",
            domain_category="education_academia",
            location="New Delhi, Delhi",
            country="IN",
            state_region="Delhi",
            city="New Delhi",
            work_mode="onsite",
            salary_min=900000,
            salary_max=1300000,
            salary_currency="INR",
            employment_type="full_time",
            description_text=(
                "Assistant Professor in New Delhi requiring PhD, UGC NET, "
                "Curriculum Design, Pedagogy, Scopus, and NAAC experience."
            ),
            is_agency=False,
            is_active=True,
            posted_at=now - timedelta(days=1),
            last_seen_at=now,
        ),
        CanonicalJob(
            dedup_fingerprint=compute_dedup_fingerprint(
                "Agency Staffers", "Assistant Professor - Economics", "New Delhi"
            ),
            canonical_url="https://agency.example.in/jobs/econ-2",
            source_urls=[{"provider": "jooble", "url": "https://agency.example.in/jobs/econ-2"}],
            company="Agency Staffers",
            title="Assistant Professor - Economics",
            normalized_title="assistant professor economics",
            domain_category="education_academia",
            location="New Delhi, Delhi",
            country="IN",
            state_region="Delhi",
            city="New Delhi",
            work_mode="onsite",
            salary_min=900000,
            salary_max=1200000,
            salary_currency="INR",
            employment_type="full_time",
            description_text="Hiring on behalf of client for Assistant Professor.",
            is_agency=True,
            is_active=True,
            posted_at=now - timedelta(days=2),
            last_seen_at=now,
        ),
        CanonicalJob(
            dedup_fingerprint=compute_dedup_fingerprint(
                "FinTech Corp", "HR Manager", "Bengaluru"
            ),
            canonical_url="https://fintech.example.in/hr-1",
            source_urls=[{"provider": "adzuna", "url": "https://fintech.example.in/hr-1"}],
            company="FinTech Corp",
            title="HR Manager",
            normalized_title="hr manager",
            domain_category="human_resources",
            location="Bengaluru, Karnataka",
            country="IN",
            state_region="Karnataka",
            city="Bengaluru",
            work_mode="hybrid",
            salary_min=1500000,
            salary_max=2000000,
            salary_currency="INR",
            employment_type="full_time",
            description_text="HRBP, Payroll, POSH, Statutory Compliance.",
            is_agency=False,
            is_active=True,
            posted_at=now - timedelta(days=3),
            last_seen_at=now,
        ),
        CanonicalJob(
            dedup_fingerprint=compute_dedup_fingerprint(
                "Old College", "Assistant Professor", "New Delhi"
            ),
            canonical_url="https://old.example.edu.in/econ-old",
            source_urls=[{"provider": "india_rss", "url": "https://old.example.edu.in/econ-old"}],
            company="Old College",
            title="Assistant Professor",
            normalized_title="assistant professor",
            domain_category="education_academia",
            location="New Delhi, Delhi",
            country="IN",
            state_region="Delhi",
            city="New Delhi",
            work_mode="onsite",
            salary_min=800000,
            salary_max=1000000,
            salary_currency="INR",
            employment_type="full_time",
            description_text="PhD and UGC NET Assistant Professor.",
            is_agency=False,
            is_active=True,
            posted_at=now - timedelta(days=45),
            last_seen_at=now,
        ),
    ]
    async with session_factory() as session:
        session.add_all(jobs)
        await session.commit()


async def test_preset_crud_isolation_and_scrollable_feed(
    test_app: tuple[FastAPI, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify preset CRUD, user_b 404 isolation, Gate 2 hard rejects, and pagination."""
    app, session_factory, settings = test_app
    await _seed_sample_jobs(session_factory)

    client_a = await sign_in_local_user(
        app,
        settings,
        email="meera.feed@example.edu",
        name="Dr. Meera",
    )
    client_b = await sign_in_local_user(
        app,
        settings,
        email="other.feed@example.com",
        name="Other User",
    )

    try:
        resume_bytes = (
            b"Dr. Meera Iyer | meera@example.edu | +91-9811122233 | New Delhi\n"
            b"Summary\nAssistant Professor with 6 years of experience in Economics.\n"
            b"Experience\nAssistant Professor, Delhi University (2020 - Present)\n"
            b"Taught 180+ students, published 12+ Scopus papers, improved pass rate by 18%.\n"
            b"Delivered 15+ Curriculum Design workshops and led NAAC audits.\n"
            b"Education\nPhD Economics, UGC NET\n"
            b"Skills\nAssistant Professor, PhD, UGC NET, "
            b"Curriculum Design, Pedagogy, Scopus, NAAC\n"
        )
        up_resp = await client_a.post(
            "/api/v1/resumes/upload",
            files={"file": ("meera.txt", resume_bytes, "text/plain")},
        )
        assert up_resp.status_code == 201

        preset_resp = await client_a.post(
            "/api/v1/presets",
            json={
                "name": "Delhi Economics Faculty",
                "is_default": True,
                "filters": {
                    "domains": ["education_academia"],
                    "target_titles": ["Assistant Professor"],
                    "allowed_work_modes": ["onsite", "hybrid"],
                    "allowed_countries": ["IN"],
                    "allowed_cities": ["New Delhi"],
                    "min_salary": 700000,
                    "must_have_keywords": ["PhD", "UGC NET", "Curriculum Design"],
                    "direct_only": True,
                    "freshness_days": 14,
                    "strong_match_threshold": 80,
                    "use_llm_judge": False,
                },
            },
        )
        assert preset_resp.status_code == 201, preset_resp.text
        preset_id = preset_resp.json()["id"]

        # Account B receives 404 when trying to mutate or delete Account A's preset
        assert (
            await client_b.put(f"/api/v1/presets/{preset_id}", json={"name": "Hijacked"})
        ).status_code == 404
        assert (await client_b.delete(f"/api/v1/presets/{preset_id}")).status_code == 404

        # Run evaluation for Account A
        eval_resp = await client_a.post(
            "/api/v1/jobs/evaluate",
            json={"preset_id": preset_id},
        )
        assert eval_resp.status_code == 200, eval_resp.text
        ev_summary = eval_resp.json()
        assert ev_summary["evaluated_count"] == 4
        assert ev_summary["strong_match_count"] == 1
        assert ev_summary["reject_count"] == 3

        # Scrollable feed: strong_match default check
        strong_feed = await client_a.get(
            "/api/v1/jobs",
            params={"preset_id": preset_id, "verdict": "strong_match", "page": 1, "page_size": 10},
        )
        assert strong_feed.status_code == 200
        strong_body = strong_feed.json()
        assert strong_body["total"] == 1
        assert strong_body["items"][0]["company"] == "Indraprastha Univ"
        assert strong_body["counts_by_verdict"]["strong_match"] == 1
        assert strong_body["counts_by_verdict"]["reject"] == 3

        # Audit rejected tab exposes Gate 2 dealbreakers (agency, wrong domain, stale age)
        reject_feed = await client_a.get(
            "/api/v1/jobs",
            params={"preset_id": preset_id, "verdict": "reject", "page": 1, "page_size": 2},
        )
        assert reject_feed.status_code == 200
        reject_body = reject_feed.json()
        assert reject_body["total"] == 3
        assert reject_body["has_more"] is True
        assert len(reject_body["items"]) == 2
        assert all(
            item["evaluation"]["gate_failed_at"] == "gate_2_deterministic"
            for item in reject_body["items"]
        )

        # Page 2 returns remaining item with has_more == False
        page2 = await client_a.get(
            "/api/v1/jobs",
            params={"preset_id": preset_id, "verdict": "reject", "page": 2, "page_size": 2},
        )
        assert page2.status_code == 200
        assert page2.json()["has_more"] is False
        assert len(page2.json()["items"]) == 1

        # Detail endpoint + browse filters
        job_id = strong_body["items"][0]["id"]
        detail = await client_a.get(f"/api/v1/jobs/{job_id}", params={"preset_id": preset_id})
        assert detail.status_code == 200
        assert detail.json()["evaluation"]["verdict"] == "strong_match"
    finally:
        await client_a.aclose()
        await client_b.aclose()


@respx.mock
async def test_gate4_nvidia_llm_judge_post_guard_and_429_fallback(
    test_app: tuple[FastAPI, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify NVIDIA Build Gate 4 judging, mandatory-gap post-guard, and 429 fallback."""
    app, session_factory, _ = test_app
    settings = make_test_settings(nvidia_key="test-nvidia-key")
    app.dependency_overrides[get_settings] = lambda: settings

    now = datetime.now(UTC)
    async with session_factory() as session:
        session.add(
            CanonicalJob(
                dedup_fingerprint=compute_dedup_fingerprint(
                    "Delhi College", "Assistant Professor", "New Delhi"
                ),
                canonical_url="https://dc.example.edu.in/1",
                source_urls=[{"provider": "india_rss", "url": "https://dc.example.edu.in/1"}],
                company="Delhi College",
                title="Assistant Professor",
                normalized_title="assistant professor",
                domain_category="education_academia",
                location="New Delhi, India",
                country="IN",
                city="New Delhi",
                work_mode="onsite",
                salary_min=900000,
                salary_max=1100000,
                salary_currency="INR",
                description_text=(
                    "Assistant Professor in New Delhi requiring PhD, UGC NET, Curriculum Design."
                ),
                is_agency=False,
                is_active=True,
                posted_at=now,
                last_seen_at=now,
            )
        )
        await session.commit()

    client = await sign_in_local_user(
        app,
        settings,
        email="judge@example.edu",
        name="Judge Test",
    )
    try:
        resume_bytes = (
            b"Dr. Meera Iyer | meera@example.edu | +91-9811122233 | New Delhi\n"
            b"Summary\nAssistant Professor with 6 years of experience.\n"
            b"Experience\nAssistant Professor (2020 - Present), taught 180+ students, +18%.\n"
            b"Education\nPhD, UGC NET\nSkills\nPhD, UGC NET, Curriculum Design, Pedagogy\n"
        )
        await client.post(
            "/api/v1/resumes/upload",
            files={"file": ("cv.txt", resume_bytes, "text/plain")},
        )
        preset_resp = await client.post(
            "/api/v1/presets",
            json={
                "name": "LLM Judge Test",
                "filters": {"domains": ["education_academia"], "use_llm_judge": True},
            },
        )
        preset_id = preset_resp.json()["id"]

        # Case 1: LLM claims strong_match with an unmet mandatory item -> MUST downgrade
        respx.post("https://integrate.api.nvidia.com/v1/chat/completions").mock(
            return_value=httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "mandatory_requirements": [
                                            {
                                                "requirement": "PhD",
                                                "met": True,
                                                "evidence_quote": "PhD",
                                            },
                                            {
                                                "requirement": "5 Scopus journal papers",
                                                "met": False,
                                                "evidence_quote": "",
                                            },
                                        ],
                                        "dealbreakers": [],
                                        "score": 88,
                                        "verdict": "strong_match",
                                    }
                                )
                            }
                        }
                    ]
                },
            )
        )
        ev_guard = (
            await client.post("/api/v1/jobs/evaluate", json={"preset_id": preset_id})
        ).json()
        assert ev_guard["llm_judged_count"] == 1
        assert ev_guard["llm_providers_used"] == ["nvidia_build"]
        # Post-check guard prevents strong_match because 1 mandatory requirement was unmet
        assert ev_guard["strong_match_count"] == 0
        assert ev_guard["stretch_count"] == 1

        # Case 2: NVIDIA returns 429 -> graceful fallback to deterministic evaluation
        respx.post("https://integrate.api.nvidia.com/v1/chat/completions").mock(
            return_value=httpx.Response(429, json={"error": "rate limit"})
        )
        ev_fallback = (
            await client.post("/api/v1/jobs/evaluate", json={"preset_id": preset_id})
        ).json()
        assert ev_fallback["evaluated_count"] == 1
        assert ev_fallback["llm_judged_count"] == 0
        assert ev_fallback["strong_match_count"] == 1
    finally:
        await client.aclose()


def test_gold_set_precision_benchmark_zero_leaks() -> None:
    """Assert frozen gold_v1 benchmark achieves 0% leaks and 100% Precision@StrongMatch."""
    report = evaluate_dataset()
    assert report.total_cases == 12
    assert report.hard_constraint_leak_rate == 0.0
    assert report.mandatory_requirement_leak_rate == 0.0
    assert report.precision_at_strong_match == 1.0
    assert report.exact_verdict_matches == 12


def test_gate2_excludes_global_remote_tech_feeds_when_disabled() -> None:
    """Verify Gate 2 rejects remotive/arbeitnow/remoteok when include_global_remote_feeds=False."""
    now = datetime.now(UTC)
    remote_job = CanonicalJob(
        dedup_fingerprint=compute_dedup_fingerprint("RemoteCloud", "Backend Engineer", "Remote"),
        canonical_url="https://remotive.com/remote-jobs/1",
        source_urls=[{"provider": "remotive", "url": "https://remotive.com/remote-jobs/1"}],
        company="RemoteCloud",
        title="Backend Engineer",
        normalized_title="backend engineer",
        domain_category="tech",
        location="Remote",
        country="GLOBAL",
        work_mode="remote",
        description_text="Python FastAPI backend.",
        is_agency=False,
        is_active=True,
        posted_at=now,
        last_seen_at=now,
    )
    adzuna_job = CanonicalJob(
        dedup_fingerprint=compute_dedup_fingerprint("City School", "Hindi Teacher", "Hyderabad"),
        canonical_url="https://adzuna.in/jobs/hindi-1",
        source_urls=[{"provider": "adzuna", "url": "https://adzuna.in/jobs/hindi-1"}],
        company="City School",
        title="Hindi Teacher",
        normalized_title="hindi teacher",
        domain_category="education_academia",
        location="Hyderabad, India",
        country="IN",
        city="Hyderabad",
        work_mode="onsite",
        description_text="PGT/TGT Hindi Teacher with B.Ed and CTET.",
        is_agency=False,
        is_active=True,
        posted_at=now,
        last_seen_at=now,
    )

    filters = SearchPresetFilters(include_global_remote_feeds=False)
    remote_reasons = evaluate_hard_gates(remote_job, filters, now=now)
    assert any("Excluded global remote tech feed posting" in reason for reason in remote_reasons)
    assert evaluate_hard_gates(adzuna_job, filters, now=now) == []


@respx.mock
async def test_one_click_jobs_scan_ingests_and_evaluates(
    test_app: tuple[FastAPI, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify POST /api/v1/jobs/scan auto-creates Profile Search, ingests, and scores in 1 call."""
    app, _, _ = test_app
    configured = make_test_settings(jooble_api_key="joo-scan-key")
    app.dependency_overrides[get_settings] = lambda: configured

    respx.post("https://jooble.org/api/joo-scan-key").mock(
        return_value=httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": "scan-hindi-1",
                        "title": "PGT Hindi Teacher",
                        "company": "Bharatiya Vidya Bhavan",
                        "location": "Hyderabad, Telangana, India",
                        "snippet": (
                            "Seeking PGT Hindi Teacher with B.Ed, CTET, and M.A Hindi in Hyderabad."
                        ),
                        "link": "https://bvb.example.edu.in/jobs/hindi-1",
                    }
                ]
            },
        )
    )

    client = await sign_in_local_user(
        app,
        configured,
        email="scan.anita@example.com",
        name="Anita Scan",
    )
    try:
        resume_bytes = (
            b"ANITA YADAV\n"
            b"PGT / TGT Hindi Teacher\n"
            b"7093196630 | anitayv4@example.com | Hyderabad, Telangana\n"
            b"TEACHING EXPERIENCE\n"
            b"Hindi Teacher, St. Ann's High School, Hyderabad (May 2023 - May 2025)\n"
            b"ACADEMIC QUALIFICATIONS\n"
            b"CTET (Qualified), B.Ed., UGC-NET, M.A. (Hindi)\n"
        )
        up = await client.post(
            "/api/v1/resumes/upload",
            files={"file": ("anita.txt", resume_bytes, "text/plain")},
        )
        assert up.status_code == 201, up.text

        scan_resp = await client.post("/api/v1/jobs/scan", json={})
        assert scan_resp.status_code == 200, scan_resp.text
        body = scan_resp.json()
        assert body["preset_id"] is not None
        assert body["inserted_count"] >= 1
        assert body["evaluated_count"] >= 1
        assert "jooble" in body["configured_providers_used"]
    finally:
        await client.aclose()


async def test_html_strip_gate2_scores_and_linkedin_filters(
    test_app: tuple[FastAPI, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify escaped HTML stripping, non-zero ATS/REL on Gate 2 rejects, and LinkedIn filters."""
    from app.providers.normalization import strip_html

    cleaned = strip_html(
        "&lt;p&gt;Build APIs with &lt;b&gt;Python&lt;/b&gt; &amp; FastAPI.&lt;/p&gt;"
    )
    assert cleaned == "Build APIs with Python & FastAPI."

    app, session_factory, settings = test_app
    now = datetime.now(UTC)
    async with session_factory() as session:
        session.add_all(
            [
                CanonicalJob(
                    dedup_fingerprint=compute_dedup_fingerprint(
                        "RemoteTech", "Python Backend Engineer", "Remote"
                    ),
                    canonical_url="https://remote.example.com/py-1",
                    source_urls=[{"provider": "remotive", "url": "https://remote.example.com/py-1"}],
                    company="RemoteTech",
                    title="&lt;b&gt;Python Backend Engineer&lt;/b&gt;",
                    normalized_title="python backend engineer",
                    domain_category="tech",
                    location="Remote",
                    country="GLOBAL",
                    city="",
                    work_mode="remote",
                    salary_min=1400000,
                    salary_max=1800000,
                    salary_currency="INR",
                    employment_type="full_time",
                    seniority="junior",
                    description_text=(
                        "&lt;p&gt;Seeking Python, FastAPI, PostgreSQL engineer.&lt;/p&gt;"
                    ),
                    is_agency=False,
                    is_active=True,
                    posted_at=now - timedelta(hours=6),
                    last_seen_at=now,
                ),
                CanonicalJob(
                    dedup_fingerprint=compute_dedup_fingerprint(
                        "ContractShop", "Old Contract Dev", "Bengaluru"
                    ),
                    canonical_url="https://contract.example.in/dev-2",
                    source_urls=[{"provider": "adzuna", "url": "https://contract.example.in/dev-2"}],
                    company="ContractShop",
                    title="Old Contract Dev",
                    normalized_title="old contract dev",
                    domain_category="tech",
                    location="Bengaluru",
                    country="IN",
                    city="Bengaluru",
                    work_mode="onsite",
                    salary_min=500000,
                    salary_max=600000,
                    salary_currency="INR",
                    employment_type="contract",
                    seniority="senior",
                    description_text="Contract developer role.",
                    is_agency=True,
                    is_active=True,
                    posted_at=now - timedelta(days=20),
                    last_seen_at=now,
                ),
            ]
        )
        await session.commit()

    client = await sign_in_local_user(
        app,
        settings,
        email="linkedin.filters@example.com",
        name="Filter Tester",
    )
    try:
        resume_bytes = (
            b"Rohan Kumar\nrohan@example.com | +91-9988776655 | Bengaluru\n"
            b"Summary\nBackend engineer skilled in Python, FastAPI, PostgreSQL.\n"
            b"Experience\nBackend Engineer, DevCo (2023 - Present)\n"
            b"Built 12+ FastAPI APIs with 99.9% uptime.\n"
            b"Skills\nPython, FastAPI, PostgreSQL\n"
        )
        up = await client.post(
            "/api/v1/resumes/upload",
            files={"file": ("rohan.txt", resume_bytes, "text/plain")},
        )
        assert up.status_code == 201

        preset_resp = await client.post(
            "/api/v1/presets",
            json={
                "name": "India Onsite Only",
                "is_default": True,
                "filters": {
                    "domains": ["tech"],
                    "allowed_countries": ["IN"],
                    "allowed_cities": ["Bengaluru"],
                    "direct_only": True,
                    "use_llm_judge": False,
                },
            },
        )
        assert preset_resp.status_code == 201
        preset_id = preset_resp.json()["id"]

        await client.post("/api/v1/jobs/evaluate", json={"preset_id": preset_id})

        # Gate 2 rejected RemoteTech must still expose non-zero ATS/REL + clean text
        feed = await client.get(
            "/api/v1/jobs",
            params={
                "preset_id": preset_id,
                "date_posted": "24h",
                "seniority": "junior",
                "employment_type": "full_time",
                "work_mode": "remote,hybrid",
                "min_salary": 1000000,
                "direct_only": "true",
            },
        )
        assert feed.status_code == 200
        body = feed.json()
        assert body["total"] == 1
        item = body["items"][0]
        assert "<p>" not in item["description_text"]
        assert "<b>" not in item["title"]
        assert item["evaluation"]["verdict"] == "reject"
        assert item["evaluation"]["gate_failed_at"] == "gate_2_deterministic"
        assert item["evaluation"]["ats_score"] > 0
        assert item["evaluation"]["relevance_score"] > 0
    finally:
        await client.aclose()
