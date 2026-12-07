> **Docs**: [README](../README.md) | [PRD](./PRD.md) | [TRD](./TRD.md) | [DESIGN](./DESIGN.md) | [ARCHITECTURE](./ARCHITECTURE.md) | [FLOWS](./FLOWS.md) | [UI-SPEC](./UI-SPEC.md) | [PROVIDERS](./PROVIDERS.md) | [CODEBASE_MAP](./CODEBASE_MAP.md) | [DECISIONS](./DECISIONS.md) | [GUARDRAILS](./GUARDRAILS.md) | [TESTS-INSTRUCTIONS](./TESTS-INSTRUCTIONS.md) | [TASKS](./TASKS.md)

# Codebase Map (CODEBASE_MAP) — JobRadar

## 1. Current Repository State (Phase 5 Complete)

```text
JobFinder/ (JobRadar)
├── LICENSE                                 # MIT License
├── README.md                               # Project overview & doc index
├── .gitignore                              # Excludes .venv, .env, caches, node_modules, *.db
├── .env.example                            # Env variable template (zero real secrets)
├── pyproject.toml                          # jobradar Python 3.12+ dependencies & tool configs
├── pyrefly.toml                            # Pyrefly config (.venv interpreter)
├── pyrightconfig.json                      # Pyright config (.venv interpreter)
├── config.yaml                             # Non-secret config (trust.scorer=scam_rules, scam ML off, providers)
├── docker-compose.yml                      # Local PostgreSQL 16 dev service
├── docs/                                   # 13 canonical files (including PROVIDERS.md & ADR-001..015)
├── evals/
│   ├── datasets/gold_v1.json               # 12 multi-domain India + Global Remote precision test cases
│   └── run_precision_eval.py               # Precision@StrongMatch & zero-leak benchmark runner
├── backend/
│   ├── alembic.ini                         # Alembic config
│   ├── alembic/                            # Schema migrations (0001_initial_schema.py, 0002_local_password_auth.py)
│   ├── app/
│   │   ├── main.py                         # FastAPI app factory and CORS
│   │   ├── core/                           # config.py, db.py, security.py (scrypt password hashing + JWT + CSRF)
│   │   ├── models/                         # User, Resume, CandidateProfile, SearchPreset, Jobs, Usage, Apps, Alerts
│   │   ├── schemas/                        # common.py, providers.py, matching.py, tracker.py
│   │   ├── providers/                      # Adzuna, Jooble, Careerjet, IndiaRSS, Remote feeds, ATS boards, BYOK
│   │   ├── services/
│   │   │   ├── trust.py                    # BaseTrustScorer, NoOpTrustScorer, scam_rules resolver
│   │   │   ├── scam_rules.py               # Phase 5 DeterministicScamRulesScorer (zero AI/ML)
│   │   │   ├── resume_parser.py            # pymupdf + python-docx multi-domain profile extractor
│   │   │   ├── ats_scorer.py               # Deterministic ATS scorer
│   │   │   ├── llm_router.py               # httpx router (NVIDIA Build -> Gemini Free -> OpenRouter)
│   │   │   ├── usage.py                    # ProviderUsageLog writer, Adzuna 1,000/mo quota check
│   │   │   ├── ingestion.py                # Multi-provider ingestion, trust hook, SHA-256 dedup
│   │   │   ├── salary.py                   # 7d cache + Adzuna histogram + posting fallback
│   │   │   ├── matcher.py                  # Gate 2 hard & trust filters, Gate 3 ATS fit, Gate 4 LLM judge
│   │   │   └── scheduler.py                # APScheduler factory & unseen-job delta alert runner
│   │   └── api/v1/                         # health, auth, resumes, profiles (+ sync-preset), providers, salary, usage, presets, jobs (+ scan), applications, alerts
│   └── tests/                              # Unit & API tests (including test_scam_rules.py)
└── frontend/                               # React 18 + Vite 6 + Tailwind + Vitest SPA (NothingOS 4-tab UI, TagAutocompleteInput, SystemPage)
```

## 2. Planned Additions (Phase 6 — Final Phase)

- **Phase 6 (Final Phase)**: `backend/app/services/jobshield.py` (`JobShieldClientScorer`) integrating companion JobShield service via `BaseTrustScorer`.
