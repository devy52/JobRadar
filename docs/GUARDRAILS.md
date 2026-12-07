> **Docs**: [README](../README.md) | [PRD](./PRD.md) | [TRD](./TRD.md) | [DESIGN](./DESIGN.md) | [ARCHITECTURE](./ARCHITECTURE.md) | [FLOWS](./FLOWS.md) | [UI-SPEC](./UI-SPEC.md) | [PROVIDERS](./PROVIDERS.md) | [CODEBASE_MAP](./CODEBASE_MAP.md) | [DECISIONS](./DECISIONS.md) | [GUARDRAILS](./GUARDRAILS.md) | [TESTS-INSTRUCTIONS](./TESTS-INSTRUCTIONS.md) | [TASKS](./TASKS.md)

# Guardrails & Invariants (GUARDRAILS) — JobRadar

## 1. Architecture & Dependency Invariants

1. **Zero AI/ML for Scam Detection**: `scam_detection.ml_classifier_enabled` MUST remain `false`. Scam/fake job detection uses deterministic rules (Phase 5) and companion JobShield (Phase 6) only.
2. **Prohibited Components**:
   - **No Docling** (use lightweight `pymupdf` + `python-docx`).
   - **No ML Scam Classifier**.
   - **No Fireworks AI** (rejected on config load and prohibited in `llm_router.py`).
   - **No External OAuth Setup Required** (built-in local email/password auth with `scrypt` hashing).
3. **Graceful LLM Degradation**: Matching and ATS scoring MUST continue working deterministically even when `NVIDIA_API_KEY`, `GEMINI_API_KEY`, and `OPENROUTER_API_KEY` are unset or rate-limited.

## 2. Relevance & ATS Scoring Invariants

1. **Hard Deterministic Supremacy**: Jobs failing Gate 2 constraints (location, work mode, domain exclusion, salary floor, excluded keywords/companies, agency filter) MUST be marked `reject` with explicit `gate_failed_at` and `dealbreakers[]` and MUST NOT be overridden by LLM output.
2. **Missing Mandatory Credentials**: If a job requires credentials/skills absent from the candidate's resume/profile, it MUST NOT be labeled `strong_match`.
3. **ATS Score Transparency**: Every ATS score reports exact subscores, `matched_keywords`, and `missing_required_keywords` deterministically.

## 3. Provider Quota & Anti-Scraping Guardrails

1. **Adzuna 1,000 Calls/Month Hard Stop**: Live calls check `provider_usage_logs` before hitting Adzuna; once the safety cap (`95%` = 950 calls) is reached, JobRadar serves cached estimates or posting-range fallbacks.
2. **Every Live Call Logged**: Uncached provider HTTP requests record a row in `provider_usage_logs`.
3. **No Walled Scraping or Anti-Bot Bypass**: Connectors MUST NEVER bypass CAPTCHAs, Cloudflare challenges, or login walls, and MUST NOT scrape LinkedIn, Indeed, Glassdoor, or Naukri login-walled pages.

## 4. Security, Secrets & Multi-Account Isolation

1. **Zero Secrets in Repo/Logs**: `NVIDIA_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `APP_SECRET_KEY`, `DATABASE_URL`, and provider keys live strictly in `.env` (gitignored). Password hashes use stdlib `hashlib.scrypt` with random salts and are never returned by API schemas. Never print, log, or serialize secrets.
2. **Strict `user_id` Isolation**: Every query on `resumes`, `candidate_profiles`, `search_presets`, `job_evaluations`, `alert_schedules`, `alert_deliveries`, and `applications` scopes by `current_user.id`.
3. **CSRF Protection**: State-mutating endpoints require valid CSRF double-submit verification alongside the `HttpOnly` session cookie.
