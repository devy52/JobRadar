> **Docs**: [README](../README.md) | [PRD](./PRD.md) | [TRD](./TRD.md) | [DESIGN](./DESIGN.md) | [ARCHITECTURE](./ARCHITECTURE.md) | [FLOWS](./FLOWS.md) | [UI-SPEC](./UI-SPEC.md) | [PROVIDERS](./PROVIDERS.md) | [CODEBASE_MAP](./CODEBASE_MAP.md) | [DECISIONS](./DECISIONS.md) | [GUARDRAILS](./GUARDRAILS.md) | [TESTS-INSTRUCTIONS](./TESTS-INSTRUCTIONS.md) | [TASKS](./TASKS.md)

# Technical Requirements Document (TRD) — JobRadar

## 1. Technology Stack & Runtime Environment

- **Language & Virtual Environment**: Python 3.12 (`py -V:Astral/CPython3.12.14`) managed in repository `.venv`. All Python execution, linting, typechecking, and testing MUST use `.\.venv\Scripts\python.exe`.
- **Backend Stack**:
  - FastAPI + Uvicorn (async ASGI)
  - Pydantic v2 + `pydantic-settings` + `PyYAML` (`config.yaml` + `.env`)
  - SQLAlchemy 2.x (async via `asyncpg` on Postgres, `aiosqlite` in unit tests) + Alembic
  - Python stdlib `hashlib.scrypt` + `pyjwt` (Local Email/Password Auth + HttpOnly JWT sessions + CSRF)
  - `pymupdf` (`fitz`) + `python-docx` (lightweight deterministic PDF/DOCX extraction; zero Docling)
  - `httpx` (async HTTP client for providers AND lightweight OpenAI-compatible free-tier LLM routing)
  - APScheduler (`>=3.10,<4.0`) for recurring preset scans
- **Database**: PostgreSQL 16 (Supabase-compatible via `DATABASE_URL`).
- **Frontend**: React 18+, Vite, TypeScript, Tailwind CSS, TanStack Query.
- **Required Root Configuration Files**: `LICENSE` (MIT), `pyproject.toml`, `pyrefly.toml`, `pyrightconfig.json`, `config.yaml`, `.env.example`, `docker-compose.yml`.

## 2. Free-Tier LLM Router Contract (Matching & Enrichment Only)

- **Scope Boundary**: LLMs are used solely for precision resume-to-JD requirement judging/enrichment (Phase 3+) and NEVER for scam/fake job detection (`scam_detection.ml_classifier_enabled: false` strictly enforced in `config.py`).
- **Supported Providers (Lightweight `httpx` REST — Fireworks Permanently Excluded)**:
  1. **NVIDIA Build (NIM)** — Primary (`https://integrate.api.nvidia.com/v1`, `NVIDIA_API_KEY`, default `meta/llama-3.3-70b-instruct`).
  2. **Google Gemini Free Tier** — Fallback 1 (`https://generativelanguage.googleapis.com/v1beta/openai`, `GEMINI_API_KEY`, default `gemini-2.5-flash`).
  3. **OpenRouter Free Tier** — Fallback 2 (`https://openrouter.ai/api/v1`, `OPENROUTER_API_KEY`, default `meta-llama/llama-3.3-70b-instruct:free`).
- **Resilience & Graceful Degradation**:
  - Bounded retries with backoff on HTTP `429`/`5xx`/timeouts, followed by automatic failover down `primary -> fallbacks[]`.
  - If no LLM keys are configured or all quotas are exhausted, matching degrades cleanly to deterministic hard filters + ATS/keyword relevance scoring.

## 3. Database Schema Specification

All user-owned tables carry `user_id` (`FK -> users.id ON DELETE CASCADE`). Portable `JSONType` (`JSON` + Postgres `JSONB` variant) supports both SQLite unit tests and Postgres 16 / Supabase.

| Table | Ownership | Key Columns |
| :--- | :--- | :--- |
| `users` | Account root | `id (PK)`, `email (unique)`, `password_hash`, `display_name`, `avatar_url`, `is_active`, `created_at`, `last_login_at` |
| `resumes` | `user_id` | `id (PK)`, `user_id (FK)`, `label`, `filename`, `mime_type`, `raw_text`, `is_active`, `created_at` |
| `candidate_profiles` | `user_id` | `id (PK)`, `user_id (FK)`, `resume_id (FK)`, `profile_json`, `updated_at` |
| `search_presets` | `user_id` | `id (PK)`, `user_id (FK)`, `name`, `filters_json`, `is_default`, `created_at`, `updated_at` |
| `raw_jobs` | Shared cache | `id (PK)`, `provider_name`, `external_id`, `source_url`, `payload_json`, `fetched_at` |
| `canonical_jobs` | Shared cache | `id (PK)`, `dedup_fingerprint (unique)`, `canonical_url`, `source_urls`, `company`, `title`, `normalized_title`, `domain_category`, `location`, `country`, `state_region`, `city`, `work_mode`, `salary_min`, `salary_max`, `salary_currency`, `employment_type`, `seniority`, `description_text`, `is_agency`, `is_active`, `trust_score`, `trust_flags`, `posted_at`, `last_seen_at` |
| `job_evaluations` | `user_id` | `id (PK)`, `user_id (FK)`, `preset_id (FK)`, `profile_id (FK)`, `canonical_job_id (FK)`, `verdict`, `gate_failed_at`, `relevance_score`, `ats_score`, `matched_terms`, `missing_requirements`, `dealbreakers`, `evaluated_at` |
| `provider_usage_logs` | System + optional `user_id` | `id (PK)`, `provider_name`, `endpoint_kind`, `user_id (FK nullable)`, `status_code`, `cached`, `error_detail`, `called_at` |
| `salary_estimates_cache` | Shared cache | `id (PK)`, `provider_name`, `country`, `role_key`, `location_key`, `currency`, `salary_min`, `salary_median`, `salary_max`, `raw_payload`, `fetched_at`, `expires_at` |
| `alert_schedules` | `user_id` | `id (PK)`, `user_id (FK)`, `preset_id (FK)`, `cron_expr`, `enabled`, `webhook_url`, `email_enabled`, `last_run_at`, `next_run_at` |
| `alert_deliveries` | `user_id` | `id (PK)`, `user_id (FK)`, `schedule_id (FK)`, `canonical_job_id (FK)`, `evaluation_id (FK)`, `channel`, `is_read`, `delivered_at` |
| `applications` | `user_id` | `id (PK)`, `user_id (FK)`, `canonical_job_id (FK)`, `evaluation_id (FK nullable)`, `status`, `jd_snapshot_text`, `ats_score_snapshot`, `notes`, `applied_at`, `updated_at` |

## 4. Core Pluggable Interfaces

1. **`BaseJobProvider` (Phase 2)**: Async fetch & normalize interface for India all-domain and global remote sources.
2. **`LlmRouter` (Phase 1 -> Phase 3)**: Lightweight `httpx` router (`nvidia_build` -> `gemini_free` -> `openrouter`).
3. **`BaseTrustScorer` (`Phase 1` `NoOpTrustScorer` -> `Phase 5` `DeterministicScamRulesScorer` -> `Phase 6 Final` `JobShieldClientScorer`)**.

## 5. REST API Surface (`/api/v1`)

| Prefix | Responsibilities |
| :--- | :--- |
| `/api/v1/auth` | Local register, login, logout, `/me` |
| `/api/v1/resumes` | Upload PDF/DOCX, list versions, activate, delete, deterministic ATS score against a JD |
| `/api/v1/profiles` | Read active `CandidateProfile`, update user-edited fields |
| `/api/v1/presets` | CRUD for search customization presets, set default |
| `/api/v1/jobs` | Scrollable browse-and-decide job feed, trigger refresh, inspect match & ATS breakdown |
| `/api/v1/salary` | Lookup cached/Adzuna salary estimate with deterministic fallback |
| `/api/v1/usage` | API usage & monthly quota dashboard metrics per provider |
| `/api/v1/alerts` | Schedule CRUD, unread delta notifications, mark read |
| `/api/v1/applications` | Application tracker CRUD, status transitions, notes |
| `/api/v1/providers` | Configured vs. missing-key provider status & custom feed/ATS board registry |
| `/api/v1/health` | App & DB health, `scam_ml_enabled: false`, `llm_configured_providers`, `trust_scorer` status |
