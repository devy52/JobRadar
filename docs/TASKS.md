> **Docs**: [README](../README.md) | [PRD](./PRD.md) | [TRD](./TRD.md) | [DESIGN](./DESIGN.md) | [ARCHITECTURE](./ARCHITECTURE.md) | [FLOWS](./FLOWS.md) | [UI-SPEC](./UI-SPEC.md) | [PROVIDERS](./PROVIDERS.md) | [CODEBASE_MAP](./CODEBASE_MAP.md) | [DECISIONS](./DECISIONS.md) | [GUARDRAILS](./GUARDRAILS.md) | [TESTS-INSTRUCTIONS](./TESTS-INSTRUCTIONS.md) | [TASKS](./TASKS.md)

# Project Tasks & Handoff Tracker (TASKS) — JobRadar

## Current state / Next step

- **Current state**: **JobRadar** (`ADR-014`, Local Auth `ADR-015`) runs the **4-tab NothingOS UI** (`Jobs`, `Profile`, `Tracker`, `System`) with fixed Summary extraction, multi-line Education block merging, clean Certification + Issuer/Date parsing, wrapped Skills merging, `Portfolio` link detection, deterministic `suggested_titles` confirmation pills, `POST /api/v1/resumes/{id}/reparse`, compact/scrollable Kanban columns (`TrackerPage.tsx`), and plain-English **Job Alerts** (`AlertsPage.tsx`).
- **Next step**: Review the refreshed `Devvrat_Yadav.pdf` profile fields in `Profile`, confirm target job titles & scan for matching jobs, then proceed to **Phase 6 (Final Phase): Companion JobShield Integration**.

---

## Phased Roadmap

### Phase 0 & 0.1 — Canonical Documentation & Alignment
- [x] Create canonical docs baseline + `docs/PROVIDERS.md` + `ADR-001` through `ADR-013`.

### Phase 1 — Foundation, Local Auth, DB Schema, Resume Parser, ATS Scorer & LLM Router
- [x] Create root files, `.venv` (Python 3.12.14), FastAPI core, ORM models, Alembic `0001_initial_schema`, `NoOpTrustScorer`, `resume_parser.py`, `ats_scorer.py`, `llm_router.py`, and Phase 1 APIs + tests.

### Phase 2 — Multi-Provider India All-Domain + Global Remote Ingestion & Adzuna Salary Estimates
- [x] Implement `BaseJobProvider`, `normalization.py`, SHA-256 dedup (`ingestion.py`), 12 providers, `usage.py`, `salary.py`, and `/providers`, `/salary`, `/usage` APIs + tests.

### Phase 3 — Search Customizations, Precision Funnel & Scrollable Feed API
- [x] Implement `/api/v1/presets`, `matcher.py` (Gate 2–4), scrollable `/api/v1/jobs` feed, and `evals/` gold-set benchmark.

### Phase 4 — React + Vite + Tailwind Frontend + Application Tracker & Scheduled Alerts
- [x] Implement `/api/v1/applications`, `/api/v1/alerts` + `scheduler.py`, and React + Vite + Tailwind UI + Vitest tests.

### Phase 5 — Deterministic Scam-Rules Engine (Zero AI/ML)
- [x] Implement `DeterministicScamRulesScorer` (`scam_rules.py`) via `BaseTrustScorer` (zero ML classifier).
- [x] Wire trust threshold enforcement into Gate 2 (`matcher.py`), `POST /api/v1/jobs/rescore-trust`, color-coded frontend trust badges, and `test_scam_rules.py`.

### Phase 6 (Final Phase) — Companion JobShield Integration
- [ ] Integrate companion **JobShield** trust-scoring service via `BaseTrustScorer` (`JobShieldClientScorer`) and composite/failover trust scoring.
