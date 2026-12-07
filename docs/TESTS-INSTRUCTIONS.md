> **Docs**: [README](../README.md) | [PRD](./PRD.md) | [TRD](./TRD.md) | [DESIGN](./DESIGN.md) | [ARCHITECTURE](./ARCHITECTURE.md) | [FLOWS](./FLOWS.md) | [UI-SPEC](./UI-SPEC.md) | [PROVIDERS](./PROVIDERS.md) | [CODEBASE_MAP](./CODEBASE_MAP.md) | [DECISIONS](./DECISIONS.md) | [GUARDRAILS](./GUARDRAILS.md) | [TESTS-INSTRUCTIONS](./TESTS-INSTRUCTIONS.md) | [TASKS](./TASKS.md)

# Testing & Evaluation Instructions (TESTS-INSTRUCTIONS) — JobRadar

## 1. Python Environment Rules

- Repository `.venv` MUST be created with Python 3.12 (`py -V:Astral/CPython3.12.14 -m venv .venv`).
- All backend commands (`pytest`, `ruff`, `pyright`, `pyrefly`, `alembic`, `uvicorn`) MUST run through `.\.venv\Scripts\python.exe` (never global Python).
- Tests MUST run deterministically offline without live external API keys or network calls unless explicitly marked `@pytest.mark.live`.

## 2. Testing Pyramid

### 2.1 Phase 1 — Auth, Config, Parser, ATS Scorer & Free-Tier LLM Router (`backend/tests/`)
- **Config & Guardrails**: Validates `config.yaml`, rejects `scam_detection.ml_classifier_enabled=True`, rejects prohibited provider `fireworks`, verifies `/api/v1/health`.
- **Local Multi-Account Isolation**: Registers and logs in distinct local accounts (`user_a`, `user_b`), verifies duplicate `409`, bad password `401`, `HttpOnly` JWT + CSRF enforcement, and asserts `user_b` receives `404` on `user_a` resumes/profiles.
- **Multi-Domain Resume Parsing & ATS Scoring**: Tests generated `.pdf` (`pymupdf`) and `.docx` (`python-docx`) fixtures across **India Assistant Professor (PhD, UGC NET)**, **India HR Manager (HRBP, Payroll, POSH)**, and **Full-Stack Engineer (Python, FastAPI, React)** — verifying accurate extraction, manual edits, and high vs. low ATS scores with explicit missing required terms.
- **Free-Tier LLM Router (`respx` mocked)**: Verifies **NVIDIA Build** primary execution, `429` failover (`nvidia_build` -> `gemini_free` -> `openrouter`), JSON extraction, and explicit rejection of `fireworks`.

### 2.2 Phase 2–4 — Providers, Salary Cache, Quota & Matching (`backend/tests/` + `evals/`)
- **Provider Contract Tests**: `respx` HTTP mocks for Adzuna, Jooble, Careerjet, India RSS, Remotive, Arbeitnow, RemoteOK, Greenhouse, Lever, Ashby, SmartRecruiters, Workable.
- **Adzuna Quota & Cache Tests**: Verifies 7-day cache hits do not increment monthly quota and reaching the 95% cap triggers deterministic `posting_range_fallback`.

### 2.3 Phase 5 & Phase 6 — Scam Rules & Companion JobShield Tests
- **Phase 5**: Fixture suite of legitimate postings vs. deterministic scam-rule triggers (zero ML).
- **Phase 6 (Final)**: Mocked + contract tests for companion JobShield trust client.

## 3. Verification Commands (PowerShell via `.venv`)

```powershell
# Lint
.\.venv\Scripts\python.exe -m ruff check backend

# Static type checking
.\.venv\Scripts\python.exe -m pyright
.\.venv\Scripts\pyrefly.exe check

# Unit & API integration tests
.\.venv\Scripts\python.exe -m pytest backend/tests -v
```
