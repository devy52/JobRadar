"""Version 1 API router aggregating all resource endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import (
    alerts,
    applications,
    auth,
    health,
    jobs,
    presets,
    profiles,
    providers,
    resumes,
    salary,
    usage,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(resumes.router)
api_router.include_router(profiles.router)
api_router.include_router(providers.router)
api_router.include_router(salary.router)
api_router.include_router(usage.router)
api_router.include_router(presets.router)
api_router.include_router(jobs.router)
api_router.include_router(applications.router)
api_router.include_router(alerts.router)
