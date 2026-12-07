"""Tests for local multi-account registration, login, CSRF enforcement, and user_id isolation."""

from __future__ import annotations

import httpx
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.security import CSRF_HEADER_NAME
from tests.conftest import sign_in_local_user


async def test_local_multi_account_auth_csrf_and_strict_isolation(
    test_app: tuple[FastAPI, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify register, duplicate 409, bad password 401, login, CSRF, and 2-account isolation."""
    app, _, settings = test_app

    client_a = await sign_in_local_user(
        app,
        settings,
        email="alice.teacher@example.com",
        name="Alice Sharma",
        password="AlicePassword123!",
    )
    client_b = await sign_in_local_user(
        app,
        settings,
        email="bob.hr@example.com",
        name="Bob Nair",
        password="BobPassword123!",
    )

    try:
        # Unauthenticated /me returns 401
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as anon:
            assert (await anon.get("/api/v1/auth/me")).status_code == 401

            # Duplicate email returns 409 Conflict
            dup = await anon.post(
                "/api/v1/auth/register",
                json={
                    "email": "Alice.Teacher@example.com",
                    "display_name": "Duplicate",
                    "password": "AnotherPassword123!",
                },
            )
            assert dup.status_code == 409

            # Wrong password returns 401 Unauthorized
            bad_login = await anon.post(
                "/api/v1/auth/login",
                json={"email": "alice.teacher@example.com", "password": "wrong-password"},
            )
            assert bad_login.status_code == 401

            # Valid login returns 200 and sets session + CSRF cookies
            good_login = await anon.post(
                "/api/v1/auth/login",
                json={"email": "alice.teacher@example.com", "password": "AlicePassword123!"},
            )
            assert good_login.status_code == 200
            assert "password_hash" not in good_login.json()
            assert good_login.cookies.get(settings.yaml.auth.csrf_cookie_name)

        # Verify distinct authenticated identities
        me_a = (await client_a.get("/api/v1/auth/me")).json()
        me_b = (await client_b.get("/api/v1/auth/me")).json()
        assert me_a["id"] != me_b["id"]
        assert me_a["email"] == "alice.teacher@example.com"
        assert me_b["email"] == "bob.hr@example.com"

        # Account A uploads a resume
        sample_resume = (
            b"Alice Sharma\nalice@example.com | +91-9876543210\n"
            b"Summary\nAssistant Professor with 5 years of experience in Delhi.\n"
            b"Experience\nAssistant Professor, Delhi University (2020 - Present)\n"
            b"Education\nPhD, UGC NET qualified.\nSkills\nCurriculum Design, Pedagogy, NAAC\n"
        )
        upload_resp = await client_a.post(
            "/api/v1/resumes/upload",
            files={"file": ("alice_cv.txt", sample_resume, "text/plain")},
            data={"label": "Academic CV"},
        )
        assert upload_resp.status_code == 201, upload_resp.text
        uploaded = upload_resp.json()
        resume_a_id = uploaded["resume"]["id"]
        profile_a_id = uploaded["profile"]["id"]

        # Account B cannot list, activate, delete, or score Account A's resume, nor edit profile
        list_b = await client_b.get("/api/v1/resumes")
        assert list_b.status_code == 200
        assert list_b.json()["items"] == []

        assert (await client_b.post(f"/api/v1/resumes/{resume_a_id}/activate")).status_code == 404
        assert (await client_b.delete(f"/api/v1/resumes/{resume_a_id}")).status_code == 404
        assert (
            await client_b.post(
                f"/api/v1/resumes/{resume_a_id}/ats-score",
                json={"jd_text": "Looking for Assistant Professor with PhD and UGC NET in Delhi."},
            )
        ).status_code == 404
        assert (
            await client_b.put(
                f"/api/v1/profiles/{profile_a_id}",
                json={"locations": ["Mumbai"]},
            )
        ).status_code == 404

        # Mutating request without valid CSRF header must return 403
        saved_csrf = client_a.headers.pop(CSRF_HEADER_NAME)
        bad_csrf_resp = await client_a.put(
            f"/api/v1/profiles/{profile_a_id}",
            json={"locations": ["Mumbai"]},
        )
        assert bad_csrf_resp.status_code == 403
        client_a.headers[CSRF_HEADER_NAME] = saved_csrf

        # Logout clears session cookies
        logout_resp = await client_a.post("/api/v1/auth/logout")
        assert logout_resp.status_code == 200
        assert (await client_a.get("/api/v1/auth/me")).status_code == 401
    finally:
        await client_a.aclose()
        await client_b.aclose()
