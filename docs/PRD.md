> **Docs**: [README](../README.md) | [PRD](./PRD.md) | [TRD](./TRD.md) | [DESIGN](./DESIGN.md) | [ARCHITECTURE](./ARCHITECTURE.md) | [FLOWS](./FLOWS.md) | [UI-SPEC](./UI-SPEC.md) | [PROVIDERS](./PROVIDERS.md) | [CODEBASE_MAP](./CODEBASE_MAP.md) | [DECISIONS](./DECISIONS.md) | [GUARDRAILS](./GUARDRAILS.md) | [TESTS-INSTRUCTIONS](./TESTS-INSTRUCTIONS.md) | [TASKS](./TASKS.md)

# Product Requirements Document (PRD) — JobRadar

## 1. Product Vision & Scope

**JobRadar** is an MIT-licensed job discovery, trust-scoring, ATS-scoring, and application-tracking tool built for personal multi-account use first and clean open-source self-hosting on GitHub.

- **Geographic & Domain Scope**:
  - **India Onsite / Hybrid** across **all professions and industries**: school & college teaching, university professors/academia, HR & people operations, finance/accounting, healthcare, operations/supply chain, government/PSU, sales/admin, and software/tech.
  - **Global Remote** roles across tech, operations, support, education, and business functions.
- **Build Order**:
  - **Phases 1–4 (Core Application)**: Local email/password authentication (`hashlib.scrypt` + `HttpOnly` JWT), lightweight resume parsing (`pymupdf` + `python-docx`, no Docling), deterministic ATS scorer, multi-provider scrollable job list, deterministic hard filters + free-tier LLM precision judge (**NVIDIA Build NIM** primary with **Gemini Free** and **OpenRouter** fallbacks; **Fireworks permanently excluded**), Adzuna salary estimates, API usage dashboard, application tracker, and scheduled alerts.
  - **Phase 5 (Deterministic Scam-Rules Engine — Zero AI/ML)**: Rule-based detection of fake postings, fee scams, and suspicious domains. (ML scam classifier is permanently dropped.)
  - **Phase 6 (Final Phase — Companion JobShield Integration)**: External/companion **JobShield** integration via `BaseTrustScorer`.

## 2. Target Users & Multi-Account Isolation

- Supports **2–3+ separate personal/household accounts** on a single local or self-hosted instance via **built-in local email/password accounts** (each registered user maps to an isolated `user_id` workspace).
- Resumes, candidate profiles, search presets, job evaluations, alert schedules, usage logs, and tracked applications MUST be strictly isolated per `user_id`.

## 3. Functional Requirements

### Phases 1–4 — Core Application

- **FR-1 (Local Multi-Account Auth & Isolation)**:
  - Users MUST be able to register and sign in locally with email and password (`hashlib.scrypt` hashing) with zero external OAuth setup.
  - Users MUST be able to sign out, create 2–3+ separate accounts, and switch accounts cleanly without cross-account data or client-cache leakage.
- **FR-2 (Lightweight Resume Upload & Domain-Agnostic Profile)**:
  - Users MUST be able to upload `.pdf` and `.docx` resumes (and plain text/Markdown) parsed deterministically without Docling.
  - Extraction MUST recognize non-tech and tech professions alike (e.g., `PhD`, `UGC NET`, `B.Ed`, `SHRM`, `HRBP`, `CA`, `MBBS`, `Python`), total/role experience years, education, certifications, and India/global locations.
  - Users MUST be able to edit any extracted field and manage multiple resume versions per account.
- **FR-3 (Deterministic ATS Scorer)**:
  - Users MUST be able to score any resume against a job description and receive a transparent `0–100` score with subscores (`keywords`, `sections`, `impact`, `hygiene`), matched terms, missing required/preferred terms, and actionable recommendations.
- **FR-4 (Scrollable Browse-and-Decide Job List & Precision Matching)**:
  - Primary discovery view MUST be a **scrollable, filterable, paginated job list** across all configured providers.
  - Saved **Search Presets** MUST support: domain/category (`Education/Academia`, `HR`, `Finance`, `Healthcare`, `Operations`, `Tech`, `All`), target/excluded titles, India city/state + onsite/hybrid/remote modes, global remote eligibility, salary floor + undisclosed-salary policy, employment type, must-have/nice-to-have/excluded keywords, agency exclusion, freshness window, and enabled providers.
  - Multi-gate matching runs deterministic hard filters + keyword/ATS scoring, and uses the lightweight **Free-Tier LLM Router** (`nvidia_build` -> `gemini_free` -> `openrouter`, graceful deterministic fallback if unconfigured) to audit mandatory JD requirements against resume evidence.
- **FR-5 (Multi-Provider Discovery & `PROVIDERS.md` Compliance)**:
  - Integrates diverse India all-domain sources (Adzuna `in`, Jooble, Careerjet, public India/academic RSS feeds) alongside global remote feeds (Remotive, Arbeitnow, RemoteOK, WeWorkRemotely, HN) and direct company ATS boards (Greenhouse, Lever, Ashby, SmartRecruiters, Workable), plus optional BYOK broad search (JSearch/SerpApi).
- **FR-6 (Adzuna-Style Salary Estimates & Caching)**:
  - Target roles MUST display salary estimates powered by Adzuna (1,000 calls/month free tier), cached in Postgres (7-day TTL) with deterministic posting-range fallback when quota is reached or unconfigured.
- **FR-7 (API Usage & Quota Dashboard)**:
  - Usage Dashboard MUST show per-provider live API call counts (daily & monthly), remaining quota (e.g., `X / 1,000` for Adzuna), cache hit rate, and recent errors/statuses.
- **FR-8 (Application Tracker & Scheduled Alerts)**:
  - Track applications across `Saved`, `Applied`, `Interviewing`, `Offer`, `Rejected`, `Archived` with preserved JD snapshots, ATS score snapshots, and notes.
  - Scheduled recurring preset scans surface unseen matching roles in an in-app Alert Center.

### Phase 5 — Deterministic Scam-Rules Engine (Zero AI/ML)

- **FR-9 (Deterministic Scam-Rules Engine)**: Rule-based checks for suspicious domains, fee-demanding postings, mismatched company domains, generic scam phrases, unrealistic salary outliers, and disposable contact patterns. Zero ML scam classifier.

### Phase 6 (Final Phase) — JobShield Integration

- **FR-10 (JobShield Integration)**: Plug companion JobShield trust scoring into `BaseTrustScorer` to render verified trust scores and risk flags on every job card.

## 4. Explicit Non-Goals

- **No ML scam classifier** (scam detection is 100% deterministic rules + JobShield).
- **No Docling** (too heavy for self-hosters); **no Fireworks AI**; **no mandatory external OAuth setup**.
- **No scraping** of anti-bot/CAPTCHA/login-walled portals (LinkedIn, Indeed, Glassdoor).
- **No automated application submission**.
