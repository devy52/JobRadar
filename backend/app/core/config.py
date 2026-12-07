"""Application configuration loader combining non-secret config.yaml and .env secrets.

Purpose: Loads validated settings for JobRadar and enforces core guardrails:
zero AI/ML for scam detection (scam_detection.ml_classifier_enabled must be false),
and prohibited LLM providers (Fireworks AI) rejected anywhere in config.
Inputs: config.yaml path and environment variables (.env).
Outputs: Immutable Settings / YamlConfig instances via get_settings().
Architecture role: Single source of truth for runtime configuration across API, DB, and services.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"
PROHIBITED_PROVIDERS = frozenset({"fireworks", "fireworks_ai", "fireworks-ai"})
DEFAULT_MAX_UPLOAD_BYTES = 5 * 1024 * 1024
DEFAULT_ADZUNA_MONTHLY_QUOTA = 1000
DEFAULT_SESSION_TTL_HOURS = 168


class AppSection(BaseModel):
    """Top-level application metadata and runtime behavior."""

    name: str = "JobRadar"
    env: str = "development"
    frontend_origin: str = "http://localhost:5173"
    max_upload_bytes: int = DEFAULT_MAX_UPLOAD_BYTES


class AuthSection(BaseModel):
    """Cookie session configuration (non-secret cookie names and TTLs)."""

    session_cookie_name: str = "jobradar_session"
    csrf_cookie_name: str = "jobradar_csrf"
    session_ttl_hours: int = DEFAULT_SESSION_TTL_HOURS
    cookie_secure: bool = False


class DatabaseSection(BaseModel):
    """Database connection pool parameters."""

    pool_size: int = 10


class AdzunaProviderConfig(BaseModel):
    """Quota and caching policy for Adzuna API (1,000 free calls/month)."""

    monthly_quota: int = DEFAULT_ADZUNA_MONTHLY_QUOTA
    soft_warn_pct: int = 80
    hard_stop_pct: int = 95
    search_cache_ttl_hours: int = 6
    salary_cache_ttl_hours: int = 168


class SimpleCacheProviderConfig(BaseModel):
    """Cache policy for search-only providers."""

    search_cache_ttl_hours: int = 6


class ProvidersSection(BaseModel):
    """Job and salary provider settings."""

    adzuna: AdzunaProviderConfig = Field(default_factory=AdzunaProviderConfig)
    jooble: SimpleCacheProviderConfig = Field(default_factory=SimpleCacheProviderConfig)
    careerjet: SimpleCacheProviderConfig = Field(default_factory=SimpleCacheProviderConfig)
    india_rss_feeds: list[str] = Field(default_factory=list)
    ats_boards: dict[str, list[str]] = Field(default_factory=dict)
    enabled_by_default: list[str] = Field(default_factory=list)


class AtsWeightsConfig(BaseModel):
    """Deterministic ATS scoring component weights (must sum to 1.0)."""

    keywords: float = 0.55
    sections: float = 0.20
    impact: float = 0.15
    hygiene: float = 0.10

    @model_validator(mode="after")
    def validate_sum(self) -> AtsWeightsConfig:
        """Ensure ATS scoring weights sum to 1.0 within floating-point tolerance."""
        total = self.keywords + self.sections + self.impact + self.hygiene
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"ATS weights must sum to 1.0, got {total:.4f}")
        return self


class ScoringSection(BaseModel):
    """Scoring weights and thresholds."""

    ats_weights: AtsWeightsConfig = Field(default_factory=AtsWeightsConfig)
    default_strong_match_threshold: int = 80


class ScamDetectionSection(BaseModel):
    """Scam-detection guardrail enforcing zero ML classifier."""

    ml_classifier_enabled: bool = False
    min_trust_score_default: float = Field(default=50.0, ge=0.0, le=100.0)

    @model_validator(mode="after")
    def enforce_zero_ml_scam_detection(self) -> ScamDetectionSection:
        """Reject enabling an ML scam classifier."""
        if self.ml_classifier_enabled:
            raise ValueError(
                "scam_detection.ml_classifier_enabled must remain false "
                "(scam detection uses deterministic rules and JobShield only)."
            )
        return self


class TrustSection(BaseModel):
    """Pluggable trust scoring configuration ('noop', 'scam_rules', or Phase 6 'jobshield')."""

    scorer: str = "scam_rules"


class LlmProviderEntry(BaseModel):
    """OpenAI-compatible free-tier LLM provider endpoint configuration."""

    base_url: str
    api_key_env: str
    rpm_limit: int = 20


class LlmSlotTarget(BaseModel):
    """Target provider and model identifier for a routing slot."""

    provider: str
    model: str


class LlmSlotConfig(BaseModel):
    """Primary and ordered fallback targets for an LLM task slot."""

    primary: LlmSlotTarget
    fallbacks: list[LlmSlotTarget] = Field(default_factory=list)


class LlmSection(BaseModel):
    """Free-tier LLM router configuration (NVIDIA Build, Gemini Free, OpenRouter)."""

    enabled: bool = True
    request_timeout_seconds: int = 45
    max_retries_per_provider: int = 2
    prohibited_providers: list[str] = Field(default_factory=lambda: ["fireworks"])
    providers: dict[str, LlmProviderEntry] = Field(default_factory=dict)
    slots: dict[str, LlmSlotConfig] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_providers_and_slots(self) -> LlmSection:
        """Ensure slot targets reference known non-prohibited providers."""
        for name in self.providers:
            if name.strip().lower() in PROHIBITED_PROVIDERS:
                raise ValueError(f"Prohibited LLM provider configured: {name}")
        for slot_name, slot in self.slots.items():
            targets = [slot.primary, *slot.fallbacks]
            for target in targets:
                if target.provider.strip().lower() in PROHIBITED_PROVIDERS:
                    raise ValueError(
                        f"Prohibited LLM provider '{target.provider}' in slot '{slot_name}'."
                    )
                if self.providers and target.provider not in self.providers:
                    raise ValueError(
                        f"Unknown LLM provider '{target.provider}' in slot '{slot_name}'."
                    )
        return self


class YamlConfig(BaseModel):
    """Validated structure for config.yaml."""

    app: AppSection = Field(default_factory=AppSection)
    auth: AuthSection = Field(default_factory=AuthSection)
    database: DatabaseSection = Field(default_factory=DatabaseSection)
    providers: ProvidersSection = Field(default_factory=ProvidersSection)
    scoring: ScoringSection = Field(default_factory=ScoringSection)
    scam_detection: ScamDetectionSection = Field(default_factory=ScamDetectionSection)
    trust: TrustSection = Field(default_factory=TrustSection)
    llm: LlmSection = Field(default_factory=LlmSection)


class EnvSettings(BaseSettings):
    """Environment secrets loaded strictly from .env / OS environment."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_secret_key: str = "dev-insecure-change-me-in-env"
    database_url: str = "postgresql+asyncpg://jobradar:jobradar_dev@localhost:5432/jobradar"
    nvidia_api_key: str = ""
    gemini_api_key: str = ""
    openrouter_api_key: str = ""
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    jooble_api_key: str = ""
    careerjet_affid: str = ""
    usajobs_api_key: str = ""
    usajobs_user_agent: str = ""
    jsearch_api_key: str = ""
    serpapi_api_key: str = ""


class Settings(BaseModel):
    """Combined validated application configuration."""

    yaml: YamlConfig
    env: EnvSettings


def _assert_no_prohibited_providers(raw_data: Any) -> None:
    """Recursively scan parsed YAML keys/values to reject prohibited AI providers."""
    if isinstance(raw_data, dict):
        for key, value in raw_data.items():
            key_norm = str(key).strip().lower()
            if key_norm in PROHIBITED_PROVIDERS:
                raise ValueError(f"Prohibited provider '{key}' found in config.yaml.")
            if key_norm == "prohibited_providers":
                continue
            _assert_no_prohibited_providers(value)
    elif isinstance(raw_data, list):
        for item in raw_data:
            _assert_no_prohibited_providers(item)
    elif isinstance(raw_data, str) and raw_data.strip().lower() in PROHIBITED_PROVIDERS:
        raise ValueError(f"Prohibited provider '{raw_data}' referenced in config.yaml.")


def load_yaml_config(config_path: Path = DEFAULT_CONFIG_PATH) -> YamlConfig:
    """Load and validate config.yaml, raising explicit errors on invalid or prohibited config."""
    if not config_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")
    with config_path.open("r", encoding="utf-8") as handle:
        raw_data = yaml.safe_load(handle) or {}
    if not isinstance(raw_data, dict):
        raise ValueError("config.yaml root must be a YAML mapping.")
    _assert_no_prohibited_providers(raw_data)
    return YamlConfig.model_validate(raw_data)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance combining config.yaml and .env secrets."""
    return Settings(
        yaml=load_yaml_config(),
        env=EnvSettings(),
    )
