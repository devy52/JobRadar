> **Docs**: [README](../README.md) | [PRD](./PRD.md) | [TRD](./TRD.md) | [DESIGN](./DESIGN.md) | [ARCHITECTURE](./ARCHITECTURE.md) | [FLOWS](./FLOWS.md) | [UI-SPEC](./UI-SPEC.md) | [PROVIDERS](./PROVIDERS.md) | [CODEBASE_MAP](./CODEBASE_MAP.md) | [DECISIONS](./DECISIONS.md) | [GUARDRAILS](./GUARDRAILS.md) | [TESTS-INSTRUCTIONS](./TESTS-INSTRUCTIONS.md) | [TASKS](./TASKS.md)

# Architecture Decision Records (DECISIONS)

---

## ADR-001: Precision-First 4-Gate Funnel Over Recall-First Search

- **Date**: 2026-12-07
- **Status**: `superseded`
- **Superseded-by**: `ADR-007` (Deterministic-First Build 1 with Optional Build 3 Free-Tier LLM Plug-In)
- **Context**: Standard keyword or dense vector job search optimizes for recall, producing false positives. Initial Phase 0 design placed an LLM judge inside Gate 4 of the default pipeline.
- **Options Considered**:
  1. Pure keyword + `pgvector` cosine threshold ranking
  2. Single-pass LLM scoring over all fetched jobs
  3. 4-Gate precision funnel with Gate 4 LLM Judge
- **Trade-off Matrix**:

| Option | Precision | Free-Tier Cost | Latency | Explainability | Risk |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1. Keyword + Vector | Low-Medium | Zero | Very Fast | Low | High false-positive rate |
| 2. Single-pass LLM | Medium-High | Very High | Slow | Medium | Blows free-tier RPM/TPM limits |
| 3. 4-Gate Funnel | High | Low-Bounded | Fast-Medium | High | Relies on LLM availability in Build 1 |

- **Decision & Rationale**: Superseded for Build 1 by `ADR-007`, which keeps the precision-first multi-gate deterministic filtering and ATS/keyword evidence scoring without AI/ML in Build 1.
- **Consequences**: Core Build 1 runs with zero LLM dependencies; optional Build 3 LLM judging plugs into the same evaluation model later.
- **Supersedes / Superseded-by**: None / `ADR-007`

---

## ADR-002: Pluggable BYOK Direct-ATS & Open-API Ingestion Instead of Scraping Walled Boards

- **Date**: 2026-12-07
- **Status**: `accepted` (extended by `ADR-008`)
- **Context**: Major job portals (LinkedIn, Indeed, Glassdoor) enforce aggressive anti-bot challenges, login walls, and ToS prohibitions, while no single public API indexes every job across the internet.
- **Options Considered**:
  1. Headless browser scraping of LinkedIn/Indeed
  2. Single aggregator API only
  3. Pluggable `BaseJobConnector`: free direct ATS JSON APIs + open APIs + BYOK aggregators via config
- **Trade-off Matrix**:

| Option | Legal/ToS Compliance | Zero-Cost Out-of-Box | Breadth | Maintenance |
| :--- | :--- | :--- | :--- | :--- |
| 1. Scrape Walled Boards | Poor / Fragile | Yes | High (unstable) | Very High |
| 2. Single Aggregator | Good | No (key/cost) | Medium | Low |
| 3. Pluggable BYOK + ATS | High | Yes | High (composable) | Low-Medium |

- **Decision & Rationale**: Adopt **Option 3**, extended in `ADR-008` to cover India all-domain providers (Adzuna, Jooble, Careerjet, public India RSS) alongside global remote and ATS boards, documented in `PROVIDERS.md`.
- **Consequences**: Requires cross-source deduplication (`dedup_fingerprint`) and quota governance per provider.
- **Supersedes / Superseded-by**: None / None

---

## ADR-003: Provider-Agnostic Free-Tier LLM Router (NVIDIA Build, OpenRouter, Gemini Free, Ollama; No Fireworks)

- **Date**: 2026-12-07
- **Status**: `superseded`
- **Superseded-by**: `ADR-007` (Deferred to optional Build 3 module; Fireworks exclusion retained)
- **Context**: Phase 0 required free-tier LLM routing in Build 1. Revised scope requires **zero AI/ML in the first build**.
- **Options Considered**:
  1. Include LLM router in Build 1
  2. Defer LLM router to optional Build 3 module
- **Trade-off Matrix**:

| Option | Build 1 Simplicity | Self-Host Onboarding | AI Dependency |
| :--- | :--- | :--- | :--- |
| 1. Build 1 LLM Router | Medium | Requires API keys upfront | High |
| 2. Build 3 Optional Module | High | Zero AI keys required | None in Build 1 |

- **Decision & Rationale**: Defer free-tier LLM routing (NVIDIA Build, OpenRouter, Gemini Free, Ollama; Fireworks permanently excluded) to optional Build 3 (`ADR-007`).
- **Consequences**: Build 1 remains 100% deterministic, faster, and usable immediately with zero LLM keys.
- **Supersedes / Superseded-by**: None / `ADR-007`

---

## ADR-004: Local Multi-Account Auth with `user_id`-Scoped Postgres + `pgvector` (Supabase-Compatible)

- **Date**: 2026-12-07
- **Status**: `superseded`
- **Superseded-by**: `ADR-009` (Google Sign-In Only Authentication with Multi-Account `user_id` Isolation)
- **Context**: Initial Phase 0 design planned local email/password (`Argon2id`) accounts plus `pgvector`. Revised scope specifies **Google Sign-In only** and **no AI/ML in Build 1**.
- **Options Considered**:
  1. Local username/password auth (`Argon2id`)
  2. Google Sign-In only (`OAuth 2.0 / OIDC`) with `user_id` isolation
- **Trade-off Matrix**:

| Option | Credential Management | Multi-Account Support | Security Surface |
| :--- | :--- | :--- | :--- |
| 1. Local Passwords | Self-managed hashes | Yes | Password reset/storage burden |
| 2. Google Sign-In Only | Delegated to Google OIDC | Yes (2–3+ Google accounts) | Minimal |

- **Decision & Rationale**: Superseded by `ADR-009`.
- **Consequences**: Users authenticate via Google OAuth using distinct Google accounts for local multi-account isolation.
- **Supersedes / Superseded-by**: None / `ADR-009`

---

## ADR-005: Strictly Grounded Resume/Cover-Letter Tailoring with Claim Verification

- **Date**: 2026-12-07
- **Status**: `superseded`
- **Superseded-by**: `ADR-007` and `ADR-010` (Build 1 uses deterministic ATS Scorer; AI tailoring deferred to Build 3)
- **Context**: LLM-based resume/cover-letter tailoring is an AI feature excluded from Build 1.
- **Options Considered**:
  1. Ship LLM tailoring in Build 1
  2. Ship deterministic ATS scorer & gap analysis in Build 1; defer grounded LLM tailoring to Build 3
- **Trade-off Matrix**:

| Option | Build 1 AI Footprint | Immediate Utility | Fabrication Risk |
| :--- | :--- | :--- | :--- |
| 1. Build 1 LLM Tailoring | Violates no-AI Build 1 rule | High | Requires 2-pass verifier |
| 2. Build 1 ATS Scorer | Zero AI/ML | High (actionable keyword/format gaps) | Zero |

- **Decision & Rationale**: Superseded for Build 1 by `ADR-007` and `ADR-010`.
- **Consequences**: Build 1 delivers deterministic ATS scoring and keyword/credential gap reports; grounded LLM tailoring remains scoped for optional Build 3.
- **Supersedes / Superseded-by**: None / `ADR-007`, `ADR-010`

---

## ADR-006: LangGraph Pipeline Orchestration & Postgres-Backed APScheduler for Local Alerts

- **Date**: 2026-12-07
- **Status**: `superseded`
- **Superseded-by**: `ADR-007` (Deterministic Python services in Build 1; LangGraph deferred to Build 3; APScheduler retained)
- **Context**: LangGraph is an LLM agent framework unnecessary when Build 1 has zero AI/ML, whereas APScheduler remains appropriate for recurring deterministic scans.
- **Options Considered**:
  1. Import LangGraph in Build 1 despite no LLM calls
  2. Pure deterministic Python services + APScheduler in Build 1; LangGraph only in optional Build 3
- **Trade-off Matrix**:

| Option | Dependency Footprint | Clarity | Build 3 Extensibility |
| :--- | :--- | :--- | :--- |
| 1. LangGraph in Build 1 | Heavy / unused LLM deps | Overengineered | Same |
| 2. Deterministic Services + APScheduler | Lean | High | Clean service boundary |

- **Decision & Rationale**: Superseded by `ADR-007`. Build 1 uses clean Python async services and APScheduler without LangChain/LangGraph dependencies.
- **Consequences**: Lean `.venv`, faster startup, zero AI framework coupling in Build 1.
- **Supersedes / Superseded-by**: None / `ADR-007`

---

## ADR-007: Deterministic-First Build 1 (Zero AI/ML) with Optional Build 3 Free-Tier LLM Plug-In

- **Date**: 2026-12-07
- **Status**: `superseded`
- **Superseded-by**: `ADR-013` (No-AI/ML Scoped to Scam Detection; Lightweight NVIDIA/Gemini/OpenRouter LLM Router Enabled; JobShield Final Phase)
- **Supersedes**: `ADR-001`, `ADR-003`, `ADR-005`, `ADR-006` (for Build 1)
- **Context**: ClearRole prioritizes production-grade deterministic quality first (no AI/ML in the first build), keeping self-hosting simple, predictable, and free of LLM API keys until optionally enabled in Build 3.
- **Options Considered**:
  1. Keep AI/ML mandatory in Build 1
  2. Build 100% deterministic Build 1 (hard filters, keyword/FTS/BM25 relevance, deterministic ATS scorer, cached Adzuna salary estimates), with optional Build 3 free-tier LLM enhancement (NVIDIA Build, OpenRouter, Gemini Free, Ollama; no Fireworks)
- **Trade-off Matrix**:

| Option | Onboarding Cost | Determinism & Debuggability | Self-Host Footprint | Future Flexibility |
| :--- | :--- | :--- | :--- | :--- |
| 1. Mandatory AI in Build 1 | Needs LLM keys | Non-deterministic | Heavy | Locked to LLM |
| 2. Deterministic Build 1 + Optional Build 3 | Zero LLM keys | 100% deterministic & fast | Very lean | Clean opt-in AI layer |

- **Decision & Rationale**: Adopt **Option 2**. Build 1 contains zero AI/ML packages (`ai_features.enabled = false`). Optional Build 3 free-tier LLM routing (explicitly excluding Fireworks AI) can be added cleanly behind service interfaces later.
- **Consequences**: Every Build 1 evaluation is reproducible, fast, and auditable without external LLM rate-limit failures.
- **Supersedes / Superseded-by**: `ADR-001`, `ADR-003`, `ADR-005`, `ADR-006` / None

---

## ADR-008: India All-Domain + Global Remote Provider Strategy & `PROVIDERS.md` Quota Governance

- **Date**: 2026-12-07
- **Status**: `accepted`
- **Context**: Target roles span **India onsite/hybrid across all professions** (teachers, professors/academia, HR, finance, operations, healthcare, government/PSU, tech) plus **global remote**. Adzuna provides both broad India jobs and salary estimates under a 1,000 calls/month free tier.
- **Options Considered**:
  1. Tech-only ATS connectors (Greenhouse, Lever, Ashby)
  2. Multi-provider strategy (Adzuna India, Jooble, Careerjet, public India/academic RSS feeds, global remote boards, and tech ATS APIs) with strict quota tracking in `provider_usage_logs` and `PROVIDERS.md`
- **Trade-off Matrix**:

| Option | India Non-Tech Coverage | Salary Estimates | Quota Safety | Complexity |
| :--- | :--- | :--- | :--- | :--- |
| 1. Tech ATS Only | Poor | None | N/A | Low |
| 2. All-Domain Multi-Provider + Quota Log | Strong | Yes (Adzuna + local fallback) | High (cached + hard caps) | Medium |

- **Decision & Rationale**: Adopt **Option 2** and maintain `docs/PROVIDERS.md` as the canonical specification for limits, caching TTLs, and attribution terms.
- **Consequences**: Requires `provider_usage_logs`, `salary_estimates_cache`, and a Usage Dashboard (`/usage`).
- **Supersedes / Superseded-by**: Extends `ADR-002` / None

---

## ADR-009: Google Sign-In Only Authentication with Multi-Account `user_id` Isolation

- **Date**: 2026-12-07
- **Status**: `superseded`
- **Superseded-by**: `ADR-015` (`Local Email/Password Authentication (hashlib.scrypt) Replacing Google-Only OAuth`)
- **Supersedes**: `ADR-004`
- **Context**: The user chose **Google sign-in only** for authentication while still wanting 2–3 isolated local accounts (switching between personal Google accounts) and deferred public hosting.
- **Options Considered**:
  1. Local username/password accounts
  2. Google OAuth 2.0 / OIDC Sign-In only, mapping `google_sub` -> `users.id`, issuing `HttpOnly` JWT session cookies + CSRF tokens
- **Trade-off Matrix**:

| Option | Auth Simplicity | Security | 2–3 Local Accounts | Offline Use |
| :--- | :--- | :--- | :--- | :--- |
| 1. Local Passwords | More code (hashing/reset) | Self-managed | Yes | Yes |
| 2. Google OIDC Only | Minimal & standard | Delegated to Google | Yes (distinct Google logins) | Requires OAuth redirect once per session |

- **Decision & Rationale**: Adopt **Option 2**. Store `google_sub` uniquely on `users` and enforce `user_id` scoping across all user tables.
- **Consequences**: Self-hosters configure `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `.env` with `http://localhost:8000/api/v1/auth/google/callback` for local use.
- **Supersedes / Superseded-by**: `ADR-004` / `ADR-015`

---

## ADR-010: Lightweight Deterministic Resume Parsing (`pymupdf` + `python-docx`) & ATS Scorer; Drop Docling

- **Date**: 2026-12-07
- **Status**: `accepted`
- **Supersedes**: `ADR-005` (with `ADR-007`)
- **Context**: Docling pulls large ML/vision dependencies that are too heavy for self-hosters, and Build 1 excludes AI/ML.
- **Options Considered**:
  1. Docling document parser
  2. Lightweight deterministic `pymupdf` + `python-docx` extraction + rule-based multi-domain `CandidateProfile` parser + deterministic ATS scorer
- **Trade-off Matrix**:

| Option | Install Size | Speed | Self-Hoster Friendly | Build 1 Compatibility |
| :--- | :--- | :--- | :--- | :--- |
| 1. Docling | Very Heavy (GBs / ML deps) | Slow | Poor | Violates no-AI Build 1 rule |
| 2. PyMuPDF + python-docx | Lightweight (~MBs) | Sub-second | Excellent | 100% deterministic |

- **Decision & Rationale**: Adopt **Option 2**. Explicitly drop Docling and build a domain-agnostic lexicon & section parser supporting teaching/academia, HR, finance, healthcare, operations, and tech resumes.
- **Consequences**: Complex multi-column scanned PDFs without embedded text require OCR externally; standard digital PDFs and DOCX parse cleanly in milliseconds.
- **Supersedes / Superseded-by**: `ADR-005` / None

---

## ADR-011: Pluggable `BaseTrustScorer` Boundary for Build 2 Scam-Rules Engine & Companion JobShield Integration

- **Date**: 2026-12-07
- **Status**: `accepted`
- **Context**: The user dropped the ML scam classifier and set the build order as: (1) core application first, (2) deterministic **scam-rules engine** and **JobShield** integration later.
- **Options Considered**:
  1. Hardcode trust checks into ingestion/UI later (requiring schema & pipeline changes)
  2. Define `BaseTrustScorer` (`NoOpTrustScorer` in Build 1) and reserve `trust_score` / `trust_flags` columns on `canonical_jobs` from Day 1
- **Trade-off Matrix**:

| Option | Build 1 Simplicity | Build 2 Migration Effort | ML Dependency |
| :--- | :--- | :--- | :--- |
| 1. Ad-hoc later | Same | High (schema/API churn) | None |
| 2. Pluggable Interface Day 1 | Clean | Drop-in implementation | None (ML classifier dropped) |

- **Decision & Rationale**: Adopt **Option 2**. Build 1 wires `NoOpTrustScorer` behind `BaseTrustScorer` and persists nullable `trust_score` and `trust_flags` fields on `canonical_jobs`, enabling seamless Build 2 plug-in of deterministic scam rules and external JobShield scoring.
- **Consequences**: Minimal Day 1 schema overhead; zero ML classifier code anywhere.
- **Supersedes / Superseded-by**: None / None

---

## ADR-012: MIT Open-Source Licensing & Self-Host-First Packaging under Project Name ClearRole

- **Date**: 2026-12-07
- **Status**: `superseded`
- **Superseded-by**: `ADR-014` (`Project Rebrand from ClearRole to JobRadar`)
- **Context**: The project is intended for personal use first, then self-hosted and published on GitHub under the MIT License for anyone to run.
- **Options Considered**:
  1. Generic working title (`JobFinder`) without explicit open-source license
  2. Distinct MIT-licensed open-source branding (**ClearRole**) with Docker Compose Postgres + `.env.example` + clean self-hosting docs
- **Trade-off Matrix**:

| Option | Discoverability | Legal Clarity | Self-Host Readiness |
| :--- | :--- | :--- | :--- |
| 1. Generic Title | Low | Unclear | Basic |
| 2. ClearRole (MIT) | Distinct & domain-neutral | Clear (`LICENSE` MIT) | High |

- **Decision & Rationale**: Adopt **ClearRole** under the MIT License (`LICENSE` at repository root).
- **Consequences**: Name reflects domain-neutral clarity (applicable to teachers, professors, HR, finance, and tech alike) and trust scoring.
- **Supersedes / Superseded-by**: None / `ADR-014`

---

## ADR-013: No-AI/ML Scoped to Scam Detection; Lightweight NVIDIA/Gemini/OpenRouter Router Enabled; JobShield Final Phase

- **Date**: 2026-12-07
- **Status**: `accepted`
- **Supersedes**: `ADR-007` (clarifies scope of "no AI/ML" and activates free-tier LLM routing for precision matching while keeping scam detection strictly rule-based and placing JobShield as the final phase)
- **Context**: The user clarified that "no AI/ML" applies specifically to **core job scam posting detection** (ML scam classifier remains permanently dropped), whereas free-tier LLMs — specifically **NVIDIA Build (NIM)** primary with **Google Gemini Free** and **OpenRouter** fallbacks (**Fireworks AI permanently excluded**) — are recommended for precision resume-to-JD requirement judging. Additionally, **JobShield integration** is explicitly placed as the **final phase** (Phase 6, after Phase 5 Deterministic Scam-Rules Engine).
- **Options Considered**:
  1. Keep all LLMs disabled until Build 3
  2. Enable a lightweight `httpx`-based Free-Tier LLM Router (`nvidia_build` -> `gemini_free` -> `openrouter`, zero heavy LangChain/Docling bloat) for matching/enrichment while keeping deterministic hard filters, ATS scoring, and scam detection 100% deterministic
- **Trade-off Matrix**:

| Option | Precision Matching | Dependency Footprint | Scam-Detection Determinism | Self-Host Graceful Degradation |
| :--- | :--- | :--- | :--- | :--- |
| 1. Defer all LLMs | Deterministic only | Lean | 100% deterministic | Always works without LLM keys |
| 2. Lightweight `httpx` Free LLM Router + Deterministic Core | Very High (NVIDIA Build NIM + fallbacks) | Very Lean (`httpx` only) | 100% deterministic (`ml_classifier_enabled: false`) | Falls back cleanly to deterministic mode if keys omitted |

- **Decision & Rationale**: Adopt **Option 2**. Keep scam detection strictly deterministic (`scam_detection.ml_classifier_enabled = false`), schedule JobShield as the final phase (Phase 6), and provide a clean `httpx`-based OpenAI-compatible router defaulting to **NVIDIA Build (`meta/llama-3.3-70b-instruct`)** with **Google Gemini Free** and **OpenRouter** fallbacks (Fireworks permanently excluded).
- **Consequences**: Core app installs with minimal dependencies, operates deterministically even without LLM keys, achieves higher JD requirement precision when `NVIDIA_API_KEY` / `GEMINI_API_KEY` / `OPENROUTER_API_KEY` are supplied, and keeps scam detection free of opaque ML models.
- **Supersedes / Superseded-by**: `ADR-007` / None

---

## ADR-014: Project Rebrand from ClearRole to JobRadar

- **Date**: 2026-12-07
- **Status**: `accepted`
- **Supersedes**: `ADR-012` (branding only; MIT license and self-host packaging retained)
- **Context**: Ahead of GitHub publication and live walkthrough, the user requested a catchier, concise project name that reflects broad multi-provider job discovery + scheduled alerts across all professions (teachers, professors, HR, finance, healthcare, tech) and pairs naturally with companion **JobShield**.
- **Options Considered**:
  1. Keep **ClearRole**
  2. **RoleSieve**
  3. **JobRadar**
  4. **RoleFit**
  5. **FitRole**
  6. **FitRadar**
- **Trade-off Matrix**:

| Option | Precision | Catchiness | Cross-Profession Fit | JobShield Pairing | Risk |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1. ClearRole | High | Moderate | High | Fair | Less evocative of discovery/alerts |
| 2. RoleSieve | High | Moderate-High | High | Good | Niche word |
| 3. JobRadar | High (discovery + alerts) | Highest | High | Excellent (**JobRadar** + **JobShield**) | Generic phrasing (must pair with clear subtitle) |
| 4. RoleFit | Moderate-High | Good | High | Fair | Emphasizes matching over discovery/scam filtering |
| 5. FitRole | Moderate | Moderate | High | Fair | Inverted phrasing feels less natural |
| 6. FitRadar | Low | High | Poor (sounds like fitness) | Poor | Wrong domain mental model |

- **Decision & Rationale**: Adopt **JobRadar** everywhere across packages, Docker/Postgres defaults, session/CSRF cookie names (`jobradar_session`, `jobradar_csrf`), UI titles, and documentation. Preserve **ClearRole** strictly in historical `ADR-012` / `ADR-014` records per change-control rules.
- **Consequences**: Existing local cookie sessions and Docker Postgres volumes using `clearrole` are replaced cleanly with `jobradar` defaults; MIT license and zero-ML scam-detection architecture remain unchanged.
- **Supersedes / Superseded-by**: `ADR-012` / None

---

## ADR-015: Local Email/Password Authentication (`hashlib.scrypt`) Replacing Google-Only OAuth

- **Date**: 2026-12-07
- **Status**: `accepted`
- **Supersedes**: `ADR-009`
- **Context**: Requiring Google OAuth 2.0 / OIDC forced personal users and open-source self-hosters to configure Google Cloud Console projects, OAuth consent screens, test users, and callback URIs before running JobRadar locally. Neither personal multi-account use (2–3+ accounts) nor self-hosting benefits from that external setup burden.
- **Options Considered**:
  1. Keep Google OAuth 2.0 / OIDC only (`ADR-009`)
  2. Switch to Firebase Auth (Google Sign-In)
  3. Built-in local Email + Password authentication using Python stdlib `hashlib.scrypt`, keeping `HttpOnly` HS256 JWT (`jobradar_session`) + double-submit CSRF (`jobradar_csrf`) and strict `user_id` workspace isolation
- **Trade-off Matrix**:

| Option | Self-Host Setup Friction | External Vendor Dependency | 2–3+ Local Accounts | Dependency Weight |
| :--- | :--- | :--- | :--- | :--- |
| 1. Google OIDC Only | High (Cloud Console setup) | Google Cloud OAuth | Requires separate Google accounts | `authlib` + `itsdangerous` |
| 2. Firebase Auth | High (Firebase + Cloud Console) | Google Firebase + `firebase` SDK | Via Firebase providers | Heavy |
| 3. Local Email + `scrypt` Password | Zero (works out of the box) | None | Register 2–3+ accounts locally in seconds | Zero extra packages (Python stdlib) |

- **Decision & Rationale**: Adopt **Option 3**. Remove `authlib`, `SessionMiddleware`, `google_sub`, and `GOOGLE_*` environment configuration. Store salted `hashlib.scrypt` password hashes on `users.password_hash` via Alembic migration `0002_local_password_auth`, expose `POST /api/v1/auth/register` and `POST /api/v1/auth/login`, and preserve strict `user_id` isolation across all tables.
- **Consequences**: `git clone` -> `docker compose up -d` works immediately with zero OAuth credentials; future optional OAuth providers can still be added alongside local auth if ever needed.
- **Supersedes / Superseded-by**: `ADR-009` / None
