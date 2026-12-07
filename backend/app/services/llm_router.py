"""Lightweight free-tier LLM router over httpx for precision JD-to-resume matching.

Purpose: Routes structured OpenAI-compatible chat completions across NVIDIA Build (primary),
Google Gemini Free, and OpenRouter fallbacks with retries and automatic failover.
Explicitly excludes Fireworks AI and is never used for scam/fake posting detection.
Inputs: Slot name, system/user prompts, Settings, and optional httpx.AsyncClient.
Outputs: LlmCallResult with raw/parsed content and provider/model attribution.
Architecture role: Optional precision judging/enrichment engine with deterministic fallback.
"""

from __future__ import annotations

import asyncio
import json
import os
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import PROHIBITED_PROVIDERS, LlmProviderEntry, LlmSlotTarget, Settings

RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})


class LlmRouterError(RuntimeError):
    """Raised when an LLM call fails across all configured providers or hits a guardrail."""


@dataclass(frozen=True)
class LlmCallResult:
    """Result from a completed free-tier LLM router invocation."""

    content: str
    provider: str
    model: str
    parsed_json: dict[str, Any] | None = None


class FreeTierLlmRouter:
    """Async httpx router supporting NVIDIA Build, Gemini Free, and OpenRouter fallbacks."""

    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None) -> None:
        self._settings = settings
        self._client = client

    def _resolve_api_key(self, provider_entry: LlmProviderEntry) -> str:
        """Read provider API key from EnvSettings or process environment without logging it."""
        env_attr = provider_entry.api_key_env.lower()
        from_settings = getattr(self._settings.env, env_attr, "")
        if isinstance(from_settings, str) and from_settings.strip():
            return from_settings.strip()
        return os.getenv(provider_entry.api_key_env, "").strip()

    def configured_providers(self) -> list[str]:
        """Return names of free-tier LLM providers that currently have an API key set."""
        configured: list[str] = []
        for name, entry in self._settings.yaml.llm.providers.items():
            if name.strip().lower() in PROHIBITED_PROVIDERS:
                continue
            if self._resolve_api_key(entry):
                configured.append(name)
        return configured

    def is_any_provider_configured(self) -> bool:
        """Return True if at least one allowed free-tier LLM provider is configured."""
        return len(self.configured_providers()) > 0

    async def complete_chat(
        self,
        slot_name: str,
        system_prompt: str,
        user_prompt: str,
        expect_json: bool = False,
    ) -> LlmCallResult:
        """Execute a chat completion across slot primary -> fallbacks with retry/failover."""
        llm_cfg = self._settings.yaml.llm
        if not llm_cfg.enabled:
            raise LlmRouterError("LLM routing is disabled in config.yaml.")
        if slot_name not in llm_cfg.slots:
            raise LlmRouterError(f"Unknown LLM slot: {slot_name}")

        slot = llm_cfg.slots[slot_name]
        targets: list[LlmSlotTarget] = [slot.primary, *slot.fallbacks]
        errors: list[str] = []

        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=llm_cfg.request_timeout_seconds)
        try:
            for target in targets:
                if target.provider.strip().lower() in PROHIBITED_PROVIDERS:
                    raise LlmRouterError(
                        f"Prohibited provider '{target.provider}' cannot be invoked."
                    )
                provider_cfg = llm_cfg.providers.get(target.provider)
                if provider_cfg is None:
                    errors.append(f"{target.provider}: not defined in llm.providers")
                    continue

                api_key = self._resolve_api_key(provider_cfg)
                if not api_key:
                    errors.append(f"{target.provider}: missing {provider_cfg.api_key_env}")
                    continue

                result = await self._call_with_retries(
                    client=client,
                    provider_name=target.provider,
                    provider_cfg=provider_cfg,
                    api_key=api_key,
                    model=target.model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    expect_json=expect_json,
                    max_retries=llm_cfg.max_retries_per_provider,
                    errors=errors,
                )
                if result is not None:
                    return result
        finally:
            if owns_client:
                await client.aclose()

        raise LlmRouterError(
            f"All LLM providers failed or are unconfigured for slot '{slot_name}': "
            + "; ".join(errors)
        )

    async def _call_with_retries(
        self,
        *,
        client: httpx.AsyncClient,
        provider_name: str,
        provider_cfg: LlmProviderEntry,
        api_key: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        expect_json: bool,
        max_retries: int,
        errors: list[str],
    ) -> LlmCallResult | None:
        """Attempt OpenAI-compatible chat completion with bounded backoff on transient HTTP."""
        url = provider_cfg.base_url.rstrip("/") + "/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": model,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if expect_json:
            payload["response_format"] = {"type": "json_object"}

        for attempt in range(max_retries + 1):
            try:
                response = await client.post(url, headers=headers, json=payload)
            except httpx.HTTPError as exc:
                errors.append(f"{provider_name} attempt {attempt + 1}: network error {exc}")
                if attempt < max_retries:
                    await asyncio.sleep(0.1 * (2**attempt))
                continue

            if response.status_code in RETRYABLE_STATUS_CODES:
                errors.append(
                    f"{provider_name} attempt {attempt + 1}: HTTP {response.status_code}"
                )
                if attempt < max_retries:
                    await asyncio.sleep(0.1 * (2**attempt))
                continue

            if response.status_code >= 400:
                errors.append(f"{provider_name}: HTTP {response.status_code}")
                return None

            data = response.json()
            choices = data.get("choices") or []
            if not choices:
                errors.append(f"{provider_name}: empty choices in response")
                return None
            content = str(choices[0].get("message", {}).get("content", "")).strip()
            if not content:
                errors.append(f"{provider_name}: empty message content")
                return None

            parsed: dict[str, Any] | None = None
            if expect_json:
                parsed = _extract_json_object(content)
                if parsed is None:
                    errors.append(f"{provider_name}: invalid JSON content")
                    return None

            return LlmCallResult(
                content=content,
                provider=provider_name,
                model=model,
                parsed_json=parsed,
            )
        return None


def _extract_json_object(content: str) -> dict[str, Any] | None:
    """Parse raw or fenced JSON object content from LLM output."""
    cleaned = content.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if len(lines) >= 3:
            cleaned = "\n".join(lines[1:-1]).strip()
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(cleaned[start : end + 1])
                return parsed if isinstance(parsed, dict) else None
            except json.JSONDecodeError:
                return None
        return None
