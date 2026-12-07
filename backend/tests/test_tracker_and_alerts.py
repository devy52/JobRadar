"""Tests for Application Tracker CRUD, Scheduled Delta Alerts, and strict user_id isolation."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
import respx
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.models.job import CanonicalJob
from app.providers.normalization import compute_dedup_fingerprint
from tests.conftest import sign_in_local_user


@respx.mock
async def test_application_tracker_and_scheduled_delta_alerts(
    test_app: tuple[FastAPI, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify application tracker lifecycle, delta alerts with webhook, and 404 isolation."""
    app, session_factory, settings = test_app
    now = datetime.now(UTC)

    async with session_factory() as session:
        job = CanonicalJob(
            dedup_fingerprint=compute_dedup_fingerprint(
                "Delhi University", "Assistant Professor - Economics", "New Delhi"
            ),
            canonical_url="https://du.example.edu.in/jobs/econ-1",
            source_urls=[{"provider": "india_rss", "url": "https://du.example.edu.in/jobs/econ-1"}],
            company="Delhi University",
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
            description_text=(
                "Assistant Professor in New Delhi requiring PhD, UGC NET, "
                "Curriculum Design, Pedagogy, Scopus, and NAAC experience."
            ),
            is_agency=False,
            is_active=True,
            posted_at=now,
            last_seen_at=now,
        )
        session.add(job)
        await session.commit()
        job_id = str(job.id)

    client_a = await sign_in_local_user(
        app,
        settings,
        email="tracker.a@example.edu",
        name="User A",
    )
    client_b = await sign_in_local_user(
        app,
        settings,
        email="tracker.b@example.edu",
        name="User B",
    )

    try:
        resume_bytes = (
            b"Dr. Meera Iyer | meera@example.edu | +91-9811122233 | New Delhi\n"
            b"Summary\nAssistant Professor with 6 years of experience in Economics.\n"
            b"Experience\nAssistant Professor (2020 - Present)\n"
            b"Taught 180+ students, published 12+ Scopus papers, improved pass rate by 18%.\n"
            b"Delivered 15+ Curriculum Design workshops and led NAAC audits.\n"
            b"Education\nPhD Economics, UGC NET\n"
            b"Skills\nAssistant Professor, PhD, UGC NET, Curriculum Design, Pedagogy, NAAC\n"
        )
        await client_a.post(
            "/api/v1/resumes/upload",
            files={"file": ("meera.txt", resume_bytes, "text/plain")},
        )

        preset_resp = await client_a.post(
            "/api/v1/presets",
            json={
                "name": "Delhi Econ Faculty",
                "is_default": True,
                "filters": {
                    "domains": ["education_academia"],
                    "target_titles": ["Assistant Professor"],
                    "allowed_cities": ["New Delhi"],
                    "must_have_keywords": ["PhD", "UGC NET", "Curriculum Design"],
                    "use_llm_judge": False,
                },
            },
        )
        preset_id = preset_resp.json()["id"]

        # 1. Invalid cron rejected with 422
        bad_sched = await client_a.post(
            "/api/v1/alerts/schedules",
            json={"preset_id": preset_id, "cron_expr": "invalid-cron"},
        )
        assert bad_sched.status_code == 422

        # 2. Valid schedule + webhook run
        webhook_route = respx.post("https://hooks.example.test/jobradar").mock(
            return_value=httpx.Response(200, json={"ok": True})
        )
        sched_resp = await client_a.post(
            "/api/v1/alerts/schedules",
            json={
                "preset_id": preset_id,
                "cron_expr": "0 9 * * *",
                "webhook_url": "https://hooks.example.test/jobradar",
            },
        )
        assert sched_resp.status_code == 201, sched_resp.text
        sched_id = sched_resp.json()["id"]

        run1 = (await client_a.post(f"/api/v1/alerts/schedules/{sched_id}/run")).json()
        assert run1["evaluated_count"] == 1
        assert run1["new_alerts_created"] == 1
        assert run1["webhook_sent"] is True
        assert webhook_route.call_count == 1

        # 3. Second run detects zero unseen matches (delta deduplication)
        run2 = (await client_a.post(f"/api/v1/alerts/schedules/{sched_id}/run")).json()
        assert run2["new_alerts_created"] == 0
        assert webhook_route.call_count == 1

        # 4. Alert inbox unread -> mark read
        inbox = (await client_a.get("/api/v1/alerts/inbox")).json()
        assert inbox["unread_count"] == 1
        delivery_id = inbox["items"][0]["id"]
        eval_id = inbox["items"][0]["evaluation_id"]

        read_resp = await client_a.post(f"/api/v1/alerts/inbox/{delivery_id}/read")
        assert read_resp.status_code == 200
        assert read_resp.json()["is_read"] is True
        assert (await client_a.get("/api/v1/alerts/inbox")).json()["unread_count"] == 0

        # 5. Application tracker CRUD + snapshot + duplicate 409
        app_create = await client_a.post(
            "/api/v1/applications",
            json={"canonical_job_id": job_id, "evaluation_id": eval_id, "notes": "Great fit"},
        )
        assert app_create.status_code == 201, app_create.text
        app_data = app_create.json()
        app_id = app_data["id"]
        assert app_data["status"] == "saved"
        assert app_data["ats_score_snapshot"] is not None
        assert "Assistant Professor in New Delhi" in app_data["jd_snapshot_text"]

        dup_resp = await client_a.post(
            "/api/v1/applications",
            json={"canonical_job_id": job_id},
        )
        assert dup_resp.status_code == 409

        patch_resp = await client_a.patch(
            f"/api/v1/applications/{app_id}",
            json={"status": "applied", "notes": "Submitted via university portal"},
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["status"] == "applied"
        assert patch_resp.json()["applied_at"] is not None

        list_resp = await client_a.get("/api/v1/applications")
        assert list_resp.status_code == 200
        assert list_resp.json()["counts_by_status"]["applied"] == 1

        # 6. User B isolation (404 on schedule, inbox read, application patch/delete)
        assert (await client_b.post(f"/api/v1/alerts/schedules/{sched_id}/run")).status_code == 404
        assert (await client_b.post(f"/api/v1/alerts/inbox/{delivery_id}/read")).status_code == 404
        assert (
            await client_b.patch(f"/api/v1/applications/{app_id}", json={"status": "offer"})
        ).status_code == 404
        assert (await client_b.delete(f"/api/v1/applications/{app_id}")).status_code == 404
    finally:
        await client_a.aclose()
        await client_b.aclose()
