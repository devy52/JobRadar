> **Docs**: [README](../README.md) | [PRD](./PRD.md) | [TRD](./TRD.md) | [DESIGN](./DESIGN.md) | [ARCHITECTURE](./ARCHITECTURE.md) | [FLOWS](./FLOWS.md) | [UI-SPEC](./UI-SPEC.md) | [PROVIDERS](./PROVIDERS.md) | [CODEBASE_MAP](./CODEBASE_MAP.md) | [DECISIONS](./DECISIONS.md) | [GUARDRAILS](./GUARDRAILS.md) | [TESTS-INSTRUCTIONS](./TESTS-INSTRUCTIONS.md) | [TASKS](./TASKS.md)

# System Architecture (ARCHITECTURE) — JobRadar

## 1. Architectural Overview

**JobRadar** is an MIT-licensed, modular monolith combining deterministic filtering/ATS scoring, a lightweight `httpx` free-tier LLM router for precision resume-to-JD matching, and a strict zero-ML boundary for scam/fake job detection:

- **Presentation Layer (React + Vite + Tailwind)**: Scrollable job list, local account switcher & sign-in/register form, resume uploader & profile editor, ATS scorer, usage dashboard, tracker, and alert inbox.
- **API & Auth Boundary (FastAPI)**: Local email/password sign-in (`hashlib.scrypt`), `HttpOnly` JWT cookie + CSRF protection, strict `user_id` ownership checks.
- **Core Services**:
  - Lightweight Resume Parser (`pymupdf` + `python-docx`, no Docling) & Deterministic ATS Scorer
  - Multi-Provider Ingestion & Deduplication (`Adzuna`, `Jooble`, `Careerjet`, India RSS, global remote + ATS boards)
  - Adzuna Salary Estimator + Quota-Enforced Usage Logger
  - Lightweight Free-Tier LLM Router (`httpx` over OpenAI-compatible endpoints: **NVIDIA Build primary** -> **Gemini Free** -> **OpenRouter**; **Fireworks excluded**)
  - APScheduler Delta Alert Worker
- **Trust & Scam Detection Boundary (`BaseTrustScorer`)**:
  - Phase 1: `NoOpTrustScorer`
  - Phase 5: `DeterministicScamRulesScorer` (zero AI/ML; ML scam classifier dropped)
  - Phase 6 (Final Phase): Companion **JobShield** integration

## 2. High-Level System Architecture

```mermaid
flowchart TD
    UI["React + Vite + Tailwind UI"] --> API["FastAPI REST + Auth Boundary"]
    API --> AUTH["Local Email/Password Auth + HttpOnly JWT"]
    API --> PARSER["Lightweight Resume Parser: pymupdf + python-docx"]
    API --> ATS["Deterministic ATS Scorer"]
    API --> MATCH["Precision Funnel: Hard Gates + Free LLM Judge"]
    API --> SALARY["Salary Estimator + Quota Guard"]
    API --> TRACK["Application Tracker + Usage Dashboard"]

    MATCH --> LLM["httpx Free-Tier LLM Router: NVIDIA -> Gemini -> OpenRouter"]
    INGEST["Multi-Provider Ingestion + Dedup"] --> PROVIDERS["India All-Domain + Global Remote + ATS Providers"]
    INGEST --> TRUST["BaseTrustScorer: Ph1 NoOp -> Ph5 Scam Rules -> Ph6 JobShield"]
    SCHED["APScheduler"] --> INGEST
    SCHED --> MATCH

    AUTH --> DB["PostgreSQL 16"]
    PARSER --> DB
    MATCH --> DB
    SALARY --> DB
    TRACK --> DB
    INGEST --> DB
```

## 3. Phased Build & Trust Boundary

```mermaid
flowchart LR
    P1_4["Phases 1-4: Core App Local Auth + Resume/ATS + Feed + Adzuna + NVIDIA LLM Judge"] --> P5["Phase 5: Deterministic Scam-Rules Engine Zero ML"]
    P5 --> P6["Phase 6 Final: Companion JobShield Integration"]
```

## 4. Free-Tier LLM Router & Fallback Chain

```mermaid
flowchart TD
    REQ["Matching / Judging Call"] --> KEYS{"Any Free LLM Key Configured?"}
    KEYS -->|"No"| DET["Graceful Fallback: Deterministic Relevance + ATS Only"]
    KEYS -->|"Yes"| NV["Primary: NVIDIA Build NIM"]
    NV -->|"200 OK"| OUT["Return Structured Verdict"]
    NV -->|"429 / 5xx / Timeout"| GEM["Fallback 1: Google Gemini Free"]
    GEM -->|"200 OK"| OUT
    GEM -->|"429 / 5xx / Timeout"| OR["Fallback 2: OpenRouter Free"]
    OR -->|"200 OK"| OUT
    OR -->|"Exhausted"| DET
```

## 5. Core Data Model

```mermaid
erDiagram
    USERS ||--o{ RESUMES : owns
    USERS ||--o{ CANDIDATE_PROFILES : owns
    USERS ||--o{ SEARCH_PRESETS : owns
    USERS ||--o{ JOB_EVALUATIONS : owns
    USERS ||--o{ ALERT_SCHEDULES : owns
    USERS ||--o{ ALERT_DELIVERIES : receives
    USERS ||--o{ APPLICATIONS : tracks
    USERS ||--o{ PROVIDER_USAGE_LOGS : triggers

    RESUMES ||--o{ CANDIDATE_PROFILES : produces
    SEARCH_PRESETS ||--o{ JOB_EVALUATIONS : configures
    SEARCH_PRESETS ||--o{ ALERT_SCHEDULES : schedules
    CANONICAL_JOBS ||--o{ JOB_EVALUATIONS : evaluated_in
    CANONICAL_JOBS ||--o{ APPLICATIONS : tracked_as
    ALERT_SCHEDULES ||--o{ ALERT_DELIVERIES : emits
    JOB_EVALUATIONS ||--o{ APPLICATIONS : snapshots

    USERS {
        uuid id PK
        string email UK
        string password_hash
        string display_name
    }
    RESUMES {
        uuid id PK
        uuid user_id FK
        string label
        string filename
        text raw_text
        boolean is_active
    }
    CANDIDATE_PROFILES {
        uuid id PK
        uuid user_id FK
        uuid resume_id FK
        json profile_json
    }
    SEARCH_PRESETS {
        uuid id PK
        uuid user_id FK
        string name
        json filters_json
        boolean is_default
    }
    CANONICAL_JOBS {
        uuid id PK
        string dedup_fingerprint UK
        string canonical_url
        string company
        string title
        string domain_category
        string country
        string work_mode
        float trust_score
        boolean is_active
    }
    JOB_EVALUATIONS {
        uuid id PK
        uuid user_id FK
        uuid preset_id FK
        uuid canonical_job_id FK
        string verdict
        int relevance_score
        int ats_score
    }
    PROVIDER_USAGE_LOGS {
        uuid id PK
        string provider_name
        string endpoint_kind
        boolean cached
        int status_code
    }
    SALARY_ESTIMATES_CACHE {
        uuid id PK
        string provider_name
        string country
        string role_key
        string location_key
        float salary_median
    }
    APPLICATIONS {
        uuid id PK
        uuid user_id FK
        uuid canonical_job_id FK
        string status
        int ats_score_snapshot
    }
```
