"""Health and guardrail telemetry endpoint.

Purpose: Reports application readiness, database connectivity, zero-ML scam-detection status,
configured free-tier LLM providers, and active trust scorer.
Inputs: Database session and Settings.
Outputs: HealthResponse JSON.
Architecture role: Operational health check under /api/v1/health.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.schemas.common import HealthResponse
from app.services.llm_router import FreeTierLlmRouter

router = APIRouter(prefix="/health", tags=["health"])


@router.get("", response_model=HealthResponse)
async def get_health(
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthResponse:
    """Verify database connectivity and expose non-secret guardrail status."""
    db_ok = True
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    llm_router = FreeTierLlmRouter(settings)
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        app_name=settings.yaml.app.name,
        database_ok=db_ok,
        scam_ml_enabled=settings.yaml.scam_detection.ml_classifier_enabled,
        llm_configured_providers=llm_router.configured_providers(),
        trust_scorer=settings.yaml.trust.scorer,
    )
