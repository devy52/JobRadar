"""FastAPI application factory for JobRadar.

Purpose: Initializes FastAPI app, CORS for the React UI, and mounts /api/v1 routes.
Inputs: Settings from config.yaml and .env.
Outputs: Configured ASGI FastAPI instance.
Architecture role: HTTP entry point for JobRadar backend.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the JobRadar FastAPI application."""
    cfg = settings or get_settings()
    app = FastAPI(
        title=cfg.yaml.app.name,
        version="0.1.0",
        description="Precision multi-domain job discovery, ATS scoring, and tracking.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[cfg.yaml.app.frontend_origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router)
    return app


app = create_app()
