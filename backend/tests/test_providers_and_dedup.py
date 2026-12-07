"""Tests for India all-domain + global providers, normalization, and deduplication."""

from __future__ import annotations

import httpx
import respx
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.models.job import CanonicalJob
from tests.conftest import make_test_settings, sign_in_local_user


@respx.mock
async def test_multi_provider_ingestion_all_domains_and_dedup(
    test_app: tuple[FastAPI, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify Adzuna, Jooble, Careerjet, India RSS, remote, ATS, and BYOK aggregators."""
    app, session_factory, _ = test_app
    configured_settings = make_test_settings(
        adzuna_app_id="adz-id",
        adzuna_app_key="adz-key",
        jooble_api_key="joo-key",
        careerjet_affid="cj-affid",
        jsearch_api_key="js-key",
        serpapi_api_key="serp-key",
        india_rss_feeds=["https://univ.example.edu.in/faculty-jobs.xml"],
        ats_boards={
            "greenhouse": ["acme"],
            "lever": ["beta"],
            "ashby": ["gamma"],
        },
    )
    app.dependency_overrides[get_settings] = lambda: configured_settings

    # Mock Adzuna (India Assistant Professor + India HR Manager)
    respx.get("https://api.adzuna.com/v1/api/jobs/in/search/1").mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    {
                        "id": "adz-1",
                        "title": "Assistant Professor - Economics",
                        "company": {"display_name": "Delhi Scholar University"},
                        "location": {"display_name": "New Delhi, Delhi"},
                        "description": "<p>PhD and UGC NET required. Curriculum Design.</p>",
                        "redirect_url": "https://adzuna.in/jobs/1?utm_source=adzuna",
                        "salary_min": 800000,
                        "salary_max": 1200000,
                    },
                    {
                        "id": "adz-2",
                        "title": "HR Manager",
                        "company": {"display_name": "FinServe Pvt Ltd"},
                        "location": {"display_name": "Bengaluru, Karnataka"},
                        "description": "<p>HRBP, Payroll, Statutory Compliance, POSH.</p>",
                        "redirect_url": "https://finserve.in/careers/hr?utm_source=adzuna",
                        "salary_min": 1400000,
                        "salary_max": 1800000,
                    },
                ]
            },
        )
    )

    # Mock Jooble (same HR Manager -> must deduplicate + PGT Teacher in Mumbai)
    respx.post("https://jooble.org/api/joo-key").mock(
        return_value=httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": "joo-1",
                        "title": "HR Manager",
                        "company": "FinServe Private Limited",
                        "location": "Bangalore, India",
                        "snippet": "Lead HRBP, Payroll, Statutory Compliance, POSH & Keka.",
                        "link": "https://finserve.in/careers/hr?ref=jooble",
                    },
                    {
                        "id": "joo-2",
                        "title": "PGT Mathematics Teacher",
                        "company": "National Public School",
                        "location": "Mumbai, Maharashtra",
                        "snippet": "CBSE school teacher with B.Ed and M.Sc required.",
                        "link": "https://nps.edu.in/jobs/pgt-math",
                    },
                ]
            },
        )
    )

    # Mock Careerjet (India Chartered Accountant)
    respx.get("https://public.api.careerjet.net/search").mock(
        return_value=httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "title": "Chartered Accountant",
                        "company": "Vanguard Audit LLP",
                        "locations": "Pune, Maharashtra",
                        "description": "Handle GST, TDS, Tally, and statutory auditing.",
                        "url": "https://careerjet.co.in/job/ca-1",
                        "salary_min": 1000000,
                        "salary_max": 1500000,
                        "salary_currency_code": "INR",
                    }
                ]
            },
        )
    )

    # Mock India RSS academic feed
    respx.get("https://univ.example.edu.in/faculty-jobs.xml").mock(
        return_value=httpx.Response(
            200,
            text=(
                '<?xml version="1.0" encoding="UTF-8"?>'
                "<rss version='2.0'><channel><title>Faculty Openings</title>"
                "<item><title>Associate Professor in Physics</title>"
                "<link>https://univ.example.edu.in/jobs/phys-1</link>"
                "<description>PhD with CSIR NET and Scopus publications.</description>"
                "<author>IIT Example</author><location>Chennai, India</location>"
                "</item></channel></rss>"
            ),
        )
    )

    # Mock Global Remote feeds (Remotive, Arbeitnow, RemoteOK)
    respx.get("https://remotive.com/api/remote-jobs").mock(
        return_value=httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": "rem-1",
                        "title": "Senior Backend Engineer",
                        "company_name": "RemoteCloud",
                        "candidate_required_location": "Worldwide",
                        "description": "Python, FastAPI, PostgreSQL, Docker.",
                        "url": "https://remotive.com/remote-jobs/1",
                    }
                ]
            },
        )
    )
    respx.get("https://www.arbeitnow.com/api/job-board-api").mock(
        return_value=httpx.Response(200, json={"data": []})
    )
    respx.get("https://remoteok.com/api").mock(
        return_value=httpx.Response(
            200,
            json=[
                {"legal": "RemoteOK API notice"},
                {
                    "id": "rok-1",
                    "position": "People Operations Specialist",
                    "company": "AsyncCorp",
                    "location": "Remote",
                    "description": "Remote HRBP and global onboarding.",
                    "url": "https://remoteok.com/l/rok-1",
                },
            ],
        )
    )

    # Mock ATS boards (Greenhouse, Lever, Ashby)
    respx.get("https://boards-api.greenhouse.io/v1/boards/acme/jobs").mock(
        return_value=httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": 101,
                        "title": "Staff Python Engineer",
                        "location": {"name": "Remote - Global"},
                        "content": "Python and Kubernetes",
                        "absolute_url": "https://boards.greenhouse.io/acme/jobs/101?gh_src=test",
                    }
                ]
            },
        )
    )
    respx.get("https://api.lever.co/v0/postings/beta").mock(
        return_value=httpx.Response(200, json=[])
    )
    respx.get("https://api.ashbyhq.com/posting-api/job-board/gamma").mock(
        return_value=httpx.Response(200, json={"jobs": []})
    )

    # Mock Optional BYOK Google Jobs (JSearch + SerpApi surfacing LinkedIn/Indeed)
    respx.get("https://jsearch.p.rapidapi.com/search").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {
                        "job_id": "js-1",
                        "job_title": "Clinical Research Associate",
                        "employer_name": "MedLife India",
                        "job_city": "Hyderabad",
                        "job_country": "IN",
                        "job_description": "Clinical Research and Pharmacovigilance.",
                        "job_apply_link": "https://www.linkedin.com/jobs/view/12345",
                        "job_is_remote": False,
                    }
                ]
            },
        )
    )
    respx.get("https://serpapi.com/search.json").mock(
        return_value=httpx.Response(
            200,
            json={
                "jobs_results": [
                    {
                        "job_id": "serp-1",
                        "title": "School Principal",
                        "company_name": "Heritage Academy",
                        "location": "Jaipur, India",
                        "description": "CBSE Principal with M.Ed and 10+ years leadership.",
                        "apply_options": [{"link": "https://in.indeed.com/viewjob?jk=abc"}],
                    }
                ]
            },
        )
    )

    client = await sign_in_local_user(
        app,
        configured_settings,
        email="ingest@example.com",
        name="Ingest Tester",
    )
    try:
        # 1. Provider catalog check (no secrets returned)
        prov_resp = await client.get("/api/v1/providers")
        assert prov_resp.status_code == 200
        prov_items = {item["name"]: item for item in prov_resp.json()["items"]}
        assert prov_items["adzuna"]["configured"] is True
        assert prov_items["adzuna"]["monthly_quota"] == 1000
        assert prov_items["jsearch"]["configured"] is True

        # 2. Run ingestion across all providers
        ingest_resp = await client.post(
            "/api/v1/providers/ingest",
            json={
                "country": "in",
                "providers": [
                    "adzuna",
                    "jooble",
                    "careerjet",
                    "india_rss",
                    "remotive",
                    "arbeitnow",
                    "remoteok",
                    "greenhouse",
                    "lever",
                    "ashby",
                    "jsearch",
                    "serpapi_google_jobs",
                ],
            },
        )
        assert ingest_resp.status_code == 200, ingest_resp.text
        summary = ingest_resp.json()
        # 11 total fetched, 1 deduplicated (Adzuna + Jooble HR Manager at FinServe Bengaluru)
        assert summary["total_fetched"] == 11
        assert summary["total_inserted"] == 10
        assert summary["total_deduplicated"] == 1

        async with session_factory() as session:
            jobs = (await session.execute(select(CanonicalJob))).scalars().all()
            assert len(jobs) == 10

            hr_job = next(j for j in jobs if j.title == "HR Manager")
            providers_on_hr = {s["provider"] for s in hr_job.source_urls}
            assert providers_on_hr == {"adzuna", "jooble"}
            assert hr_job.domain_category == "human_resources"
            assert hr_job.city == "Bengaluru"
            assert hr_job.salary_min == 1400000

            domains = {j.domain_category for j in jobs}
            assert {
                "education_academia",
                "human_resources",
                "finance_ops",
                "healthcare",
                "tech",
            }.issubset(domains)
    finally:
        await client.aclose()


@respx.mock
async def test_ingestion_skips_global_remote_feeds_when_disabled(
    test_app: tuple[FastAPI, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify include_global_remote_feeds=False skips global remote tech feeds."""
    app, _, _ = test_app
    configured_settings = make_test_settings(jooble_api_key="joo-key")
    app.dependency_overrides[get_settings] = lambda: configured_settings

    respx.post("https://jooble.org/api/joo-key").mock(
        return_value=httpx.Response(200, json={"jobs": []})
    )

    client = await sign_in_local_user(
        app,
        configured_settings,
        email="toggle@example.com",
        name="Toggle Tester",
    )
    try:
        direct_resp = await client.post(
            "/api/v1/providers/ingest",
            json={
                "keywords": "Hindi Teacher",
                "location": "Hyderabad",
                "country": "in",
                "include_global_remote_feeds": False,
            },
        )
        assert direct_resp.status_code == 200, direct_resp.text
        direct_providers = {
            r["provider_name"] for r in direct_resp.json()["provider_results"]
        }
        assert "remotive" not in direct_providers
        assert "arbeitnow" not in direct_providers
        assert "remoteok" not in direct_providers
        assert "jooble" in direct_providers

        preset_resp = await client.post(
            "/api/v1/presets",
            json={
                "name": "Hyderabad Schools Only",
                "is_default": True,
                "filters": {
                    "domains": ["education_academia"],
                    "allowed_cities": ["Hyderabad"],
                    "include_global_remote_feeds": False,
                },
            },
        )
        assert preset_resp.status_code == 201, preset_resp.text
        preset_id = preset_resp.json()["id"]

        preset_ingest = await client.post(
            "/api/v1/providers/ingest",
            json={
                "keywords": "Hindi Teacher",
                "location": "Hyderabad",
                "country": "in",
                "preset_id": preset_id,
            },
        )
        assert preset_ingest.status_code == 200, preset_ingest.text
        preset_providers = {
            r["provider_name"] for r in preset_ingest.json()["provider_results"]
        }
        assert "remotive" not in preset_providers
        assert "arbeitnow" not in preset_providers
        assert "remoteok" not in preset_providers
        assert "jooble" in preset_providers
    finally:
        await client.aclose()
