> **Docs**: [README](./README.md) | [PRD](./docs/PRD.md) | [TRD](./docs/TRD.md) | [DESIGN](./docs/DESIGN.md) | [ARCHITECTURE](./docs/ARCHITECTURE.md) | [FLOWS](./docs/FLOWS.md) | [UI-SPEC](./docs/UI-SPEC.md) | [PROVIDERS](./docs/PROVIDERS.md) | [CODEBASE_MAP](./docs/CODEBASE_MAP.md) | [DECISIONS](./docs/DECISIONS.md) | [GUARDRAILS](./docs/GUARDRAILS.md) | [TESTS-INSTRUCTIONS](./docs/TESTS-INSTRUCTIONS.md) | [TASKS](./docs/TASKS.md)

# JobRadar

**JobRadar** is an MIT-licensed, self-hostable job discovery, trust-scoring, ATS-scoring, and application-tracking platform built for **personal use first** and designed for clean open-source self-hosting on GitHub.

It targets **India onsite/hybrid roles across all domains** (teachers, professors/academia, HR, finance, operations, healthcare, government/PSU, and tech) alongside **global remote roles**.

## Phased Build Order

1. **Phases 1–4 — Core Application**:
   - **Local Multi-Account Auth** (`Email + Password` via `hashlib.scrypt` + `HttpOnly` JWT & CSRF) with full `user_id` isolation across 2–3+ local accounts and zero external OAuth setup.
   - **Lightweight Resume Parser (`pymupdf` + `python-docx`, no Docling) & Deterministic ATS Scorer**.
   - **Scrollable Browse-and-Decide Job Feed** across diverse India-capable & global remote providers (see [PROVIDERS.md](./docs/PROVIDERS.md)).
   - **Precision Matching Funnel**: Hard deterministic constraints + ATS/keyword scoring + optional lightweight `httpx` **Free-Tier LLM Router** (**NVIDIA Build NIM primary**, **Google Gemini Free**, and **OpenRouter** fallbacks; **Fireworks AI permanently excluded**), gracefully degrading to deterministic mode when LLM keys are omitted.
   - **Adzuna-Style Salary Estimates** (1,000 free calls/month, aggressively cached + deterministic posting-range fallback).
   - **API Usage & Quota Dashboard**, **Application Tracker**, and **Scheduled Delta Alerts**.
2. **Phase 5 — Deterministic Scam-Rules Engine (Zero ML)**:
   - Rule-based filtering for suspicious domains, fee traps, and fake postings (ML scam classifier permanently dropped).
3. **Phase 6 (Final Phase) — Companion JobShield Integration**:
   - External/companion **JobShield** trust scoring wired into `BaseTrustScorer`.

## Stack Summary

- **Backend**: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x (async), Alembic, APScheduler, `pyjwt`, `httpx`, `pymupdf`, `python-docx`
- **Database**: PostgreSQL 16 (Supabase-compatible via `DATABASE_URL`)
- **Frontend**: React, Vite, Tailwind CSS, TypeScript
- **License**: MIT ([LICENSE](./LICENSE))

## Documentation Index

| Document | Purpose |
| :--- | :--- |
| [PRD.md](./docs/PRD.md) | Product vision, India all-domain + global remote scope, functional/non-functional requirements, phase order |
| [TRD.md](./docs/TRD.md) | Stack, local auth spec, DB schema, lightweight `httpx` free-LLM router, trust/ATS interfaces, REST API |
| [DESIGN.md](./docs/DESIGN.md) | Subsystem designs: lightweight resume parser, ATS scorer, matching pipeline, Adzuna cache, Phase 5/6 hooks |
| [PROVIDERS.md](./docs/PROVIDERS.md) | Catalog of all job & salary providers, India/global coverage, free-tier quotas, caching TTLs, terms |
| [ARCHITECTURE.md](./docs/ARCHITECTURE.md) | System layers, trust boundaries, deployment topology, 4 Mermaid diagrams |
| [FLOWS.md](./docs/FLOWS.md) | End-to-end sequences (local Sign-In/Register, ATS scoring, browse feed, Adzuna salary cache, Phase 5/6 trust hook) |
| [UI-SPEC.md](./docs/UI-SPEC.md) | Scrollable job list UX, ATS scorer, Usage Dashboard, Tracker, account switcher, empty/error states |
| [CODEBASE_MAP.md](./docs/CODEBASE_MAP.md) | Live repository structure and module boundaries |
| [DECISIONS.md](./docs/DECISIONS.md) | Architecture Decision Records (`ADR-001` through `ADR-015`) |
| [GUARDRAILS.md](./docs/GUARDRAILS.md) | Precision invariants, zero-ML scam-detection guardrail, quota hard-stops, zero secrets |
| [TESTS-INSTRUCTIONS.md](./docs/TESTS-INSTRUCTIONS.md) | Testing pyramid, `.venv` Python 3.12 commands, multi-domain resume/ATS & LLM router tests |
| [TASKS.md](./docs/TASKS.md) | Active handoff block (`Current state / Next step`) and phased implementation checklist |

## Security & Credentials

- Active credentials (`NVIDIA_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, `APP_SECRET_KEY`, `DATABASE_URL`) MUST live strictly in a gitignored `.env` file copied from `.env.example`.
- Never commit, log, or paste secrets into source code, documentation, or issue reports.
