"""Tests for configuration validation, Build guardrails, and /api/v1/health."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import yaml
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, load_yaml_config


def test_config_loads_and_enforces_guardrails(tmp_path: Path) -> None:
    """Verify default config.yaml loads cleanly and prohibits ML scam detection & Fireworks."""
    cfg = load_yaml_config()
    assert cfg.app.name == "JobRadar"
    assert cfg.scam_detection.ml_classifier_enabled is False
    assert cfg.trust.scorer == "scam_rules"
    assert cfg.llm.slots["judge"].primary.provider == "nvidia_build"

    # Reject enabling ML scam classifier
    bad_ml = tmp_path / "bad_ml.yaml"
    bad_ml.write_text(
        yaml.safe_dump({"scam_detection": {"ml_classifier_enabled": True}}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="ml_classifier_enabled"):
        load_yaml_config(bad_ml)

    # Reject Fireworks anywhere in config
    bad_fw = tmp_path / "bad_fw.yaml"
    bad_fw.write_text(
        yaml.safe_dump(
            {
                "llm": {
                    "providers": {
                        "fireworks": {
                            "base_url": "https://api.fireworks.ai/inference/v1",
                            "api_key_env": "FW_KEY",
                        }
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Prohibited provider"):
        load_yaml_config(bad_fw)


async def test_health_endpoint_returns_guardrail_status(
    test_app: tuple[FastAPI, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify /api/v1/health reports DB readiness and zero-ML scam detection."""
    app, _, _ = test_app
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        resp = await client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["app_name"] == "JobRadar"
    assert body["database_ok"] is True
    assert body["scam_ml_enabled"] is False
    assert body["trust_scorer"] == "scam_rules"
    assert body["llm_configured_providers"] == []
