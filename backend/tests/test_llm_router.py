"""Tests for lightweight httpx free-tier LLM router (NVIDIA Build -> Gemini -> OpenRouter)."""

from __future__ import annotations

import httpx
import pytest
import respx

from app.services.llm_router import FreeTierLlmRouter, LlmRouterError
from tests.conftest import make_test_settings


@respx.mock
async def test_nvidia_primary_success_and_json_parse() -> None:
    """Verify NVIDIA Build NIM is used first when configured and parses JSON output."""
    settings = make_test_settings(
        nvidia_key="test-nvidia-key",
        gemini_key="test-gemini-key",
        openrouter_key="test-openrouter-key",
    )
    route = respx.post("https://integrate.api.nvidia.com/v1/chat/completions").mock(
        return_value=httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": '{"verdict": "strong_match", "score": 92}'
                        }
                    }
                ]
            },
        )
    )

    router = FreeTierLlmRouter(settings)
    assert router.configured_providers() == ["nvidia_build", "gemini_free", "openrouter"]

    result = await router.complete_chat(
        slot_name="judge",
        system_prompt="Return JSON.",
        user_prompt="Evaluate resume against JD.",
        expect_json=True,
    )
    assert route.called
    assert result.provider == "nvidia_build"
    assert result.parsed_json == {"verdict": "strong_match", "score": 92}


@respx.mock
async def test_429_failover_from_nvidia_to_gemini_and_openrouter() -> None:
    """Verify HTTP 429 rate-limit cascades cleanly NVIDIA -> Gemini Free -> OpenRouter."""
    settings = make_test_settings(
        nvidia_key="test-nvidia-key",
        gemini_key="test-gemini-key",
        openrouter_key="test-openrouter-key",
    )
    respx.post("https://integrate.api.nvidia.com/v1/chat/completions").mock(
        return_value=httpx.Response(429, json={"error": "rate limited"})
    )
    respx.post(
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    ).mock(return_value=httpx.Response(503, json={"error": "unavailable"}))
    or_route = respx.post("https://openrouter.ai/api/v1/chat/completions").mock(
        return_value=httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"verdict": "stretch"}'}}]},
        )
    )

    router = FreeTierLlmRouter(settings)
    result = await router.complete_chat(
        slot_name="judge",
        system_prompt="Return JSON.",
        user_prompt="Evaluate resume.",
        expect_json=True,
    )
    assert or_route.called
    assert result.provider == "openrouter"
    assert result.parsed_json == {"verdict": "stretch"}


async def test_unconfigured_providers_raise_clean_router_error() -> None:
    """Verify router raises explicit LlmRouterError when zero API keys are configured."""
    settings = make_test_settings()
    router = FreeTierLlmRouter(settings)
    assert router.is_any_provider_configured() is False
    with pytest.raises(LlmRouterError, match="All LLM providers failed or are unconfigured"):
        await router.complete_chat("judge", "sys", "usr")
