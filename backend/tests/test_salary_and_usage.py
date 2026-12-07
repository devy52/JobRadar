"""Tests for Adzuna salary estimates (7-day cache + 95% hard-stop fallback) & /usage."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
import respx
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.models.job import CanonicalJob
from app.models.usage import ProviderUsageLog
from app.providers.normalization import compute_dedup_fingerprint
from tests.conftest import make_test_settings, sign_in_local_user


@respx.mock
async def test_salary_estimate_cache_and_usage_dashboard(
    test_app: tuple[FastAPI, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify live Adzuna histogram -> 7-day cache hit -> Usage Dashboard counts."""
    app, _, _ = test_app
    configured_settings = make_test_settings(
        adzuna_app_id="adz-id",
        adzuna_app_key="adz-key",
    )
    app.dependency_overrides[get_settings] = lambda: configured_settings

    hist_route = respx.get("https://api.adzuna.com/v1/api/jobs/in/histogram").mock(
        return_value=httpx.Response(
            200,
            json={"histogram": {"600000": 5, "900000": 15, "1200000": 10}},
        )
    )

    client = await sign_in_local_user(
        app,
        configured_settings,
        email="salary@example.com",
        name="Salary Tester",
    )
    try:
        # 1st call -> live Adzuna histogram
        resp1 = await client.get(
            "/api/v1/salary",
            params={"role": "Assistant Professor", "country": "in", "location": "Delhi"},
        )
        assert resp1.status_code == 200, resp1.text
        data1 = resp1.json()
        assert data1["source"] == "adzuna_live"
        assert data1["cached"] is False
        assert data1["currency"] == "INR"
        assert data1["salary_min"] == 600000.0
        assert data1["salary_median"] == 900000.0
        assert data1["salary_max"] == 1200000.0
        assert data1["sample_size"] == 30
        assert hist_route.call_count == 1

        # 2nd call -> served from 7-day Postgres cache (no extra HTTP call)
        resp2 = await client.get(
            "/api/v1/salary",
            params={"role": "Assistant Professor", "country": "in", "location": "Delhi"},
        )
        assert resp2.status_code == 200
        data2 = resp2.json()
        assert data2["source"] == "adzuna_cached"
        assert data2["cached"] is True
        assert hist_route.call_count == 1

        # Usage dashboard shows 1 live + 1 cached (50% cache hit rate) and 999 remaining
        usage_resp = await client.get("/api/v1/usage")
        assert usage_resp.status_code == 200
        usage_items = {item["provider_name"]: item for item in usage_resp.json()["items"]}
        adz = usage_items["adzuna"]
        assert adz["live_calls_month"] == 1
        assert adz["cached_hits_month"] == 1
        assert adz["cache_hit_rate_pct"] == 50.0
        assert adz["remaining_quota"] == 999
        assert adz["hard_stop_reached"] is False
    finally:
        await client.aclose()


@respx.mock
async def test_adzuna_hard_stop_triggers_posting_range_fallback(
    test_app: tuple[FastAPI, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify reaching Adzuna 95% hard stop skips HTTP call and uses canonical_jobs fallback."""
    app, session_factory, _ = test_app
    configured_settings = make_test_settings(
        adzuna_app_id="adz-id",
        adzuna_app_key="adz-key",
    )
    app.dependency_overrides[get_settings] = lambda: configured_settings

    # Seed 950 live Adzuna calls this month (95% of 1,000 cap) + 2 canonical jobs with salaries
    async with session_factory() as session:
        now = datetime.now(UTC)
        for _ in range(950):
            session.add(
                ProviderUsageLog(
                    provider_name="adzuna",
                    endpoint_kind="search",
                    status_code=200,
                    cached=False,
                    called_at=now,
                )
            )
        session.add(
            CanonicalJob(
                dedup_fingerprint=compute_dedup_fingerprint("Corp A", "HR Manager", "Bengaluru"),
                canonical_url="https://example.in/hr-1",
                source_urls=[{"provider": "jooble", "url": "https://example.in/hr-1"}],
                company="Corp A",
                title="HR Manager",
                normalized_title="hr manager",
                domain_category="human_resources",
                location="Bengaluru, India",
                country="IN",
                state_region="Karnataka",
                city="Bengaluru",
                work_mode="onsite",
                salary_min=1000000,
                salary_max=1400000,
                salary_currency="INR",
                description_text="HRBP role",
            )
        )
        session.add(
            CanonicalJob(
                dedup_fingerprint=compute_dedup_fingerprint("Corp B", "HR Manager", "Bengaluru"),
                canonical_url="https://example.in/hr-2",
                source_urls=[{"provider": "careerjet", "url": "https://example.in/hr-2"}],
                company="Corp B",
                title="HR Manager",
                normalized_title="hr manager",
                domain_category="human_resources",
                location="Bengaluru, India",
                country="IN",
                state_region="Karnataka",
                city="Bengaluru",
                work_mode="hybrid",
                salary_min=1600000,
                salary_max=2000000,
                salary_currency="INR",
                description_text="HRBP role",
            )
        )
        await session.commit()

    hist_route = respx.get("https://api.adzuna.com/v1/api/jobs/in/histogram").mock(
        return_value=httpx.Response(200, json={"histogram": {"1": 1}})
    )

    client = await sign_in_local_user(
        app,
        configured_settings,
        email="quota@example.com",
        name="Quota Tester",
    )
    try:
        sal_resp = await client.get(
            "/api/v1/salary",
            params={"role": "HR Manager", "country": "in", "location": "Bengaluru"},
        )
        assert sal_resp.status_code == 200
        sal_data = sal_resp.json()
        assert not hist_route.called
        assert sal_data["source"] == "posting_range_fallback"
        assert sal_data["currency"] == "INR"
        assert sal_data["salary_min"] == 1000000.0
        assert sal_data["salary_median"] == 1500000.0
        assert sal_data["salary_max"] == 2000000.0
        assert sal_data["sample_size"] == 2

        usage_resp = await client.get("/api/v1/usage")
        assert usage_resp.status_code == 200
        adz = next(
            item for item in usage_resp.json()["items"] if item["provider_name"] == "adzuna"
        )
        assert adz["live_calls_month"] == 950
        assert adz["soft_warn_reached"] is True
        assert adz["hard_stop_reached"] is True
        assert adz["remaining_quota"] == 50
    finally:
        await client.aclose()
