> **Docs**: [README](../README.md) | [PRD](./PRD.md) | [TRD](./TRD.md) | [DESIGN](./DESIGN.md) | [ARCHITECTURE](./ARCHITECTURE.md) | [FLOWS](./FLOWS.md) | [UI-SPEC](./UI-SPEC.md) | [PROVIDERS](./PROVIDERS.md) | [CODEBASE_MAP](./CODEBASE_MAP.md) | [DECISIONS](./DECISIONS.md) | [GUARDRAILS](./GUARDRAILS.md) | [TESTS-INSTRUCTIONS](./TESTS-INSTRUCTIONS.md) | [TASKS](./TASKS.md)

# Operational Flows (FLOWS) — JobRadar

## 1. Local Account Creation, Sign-In & Multi-Account Switching

```mermaid
sequenceDiagram
    actor User
    participant UI as React UI
    participant API as FastAPI Auth
    participant DB as Postgres Users

    User->>UI: Create Account or Sign In (email, password)
    UI->>API: POST /api/v1/auth/register or /login
    API->>DB: Verify or store scrypt password_hash
    DB-->>API: User record with user_id
    API-->>UI: Set HttpOnly JWT + CSRF cookies
    User->>UI: Switch to another local account
    UI->>API: POST /api/v1/auth/logout
    API-->>UI: Clear cookies and reset client cache
    User->>UI: Sign in or register Account 2
```

## 2. Lightweight Resume Upload, Profile Edit & Deterministic ATS Scoring

```mermaid
sequenceDiagram
    actor User
    participant UI as Resume & ATS View
    participant API as FastAPI Resumes
    participant Parser as pymupdf / python-docx
    participant ATS as Deterministic ATS Scorer
    participant DB as Postgres Store

    User->>UI: Upload PDF or DOCX resume
    UI->>API: POST /api/v1/resumes/upload
    API->>Parser: Extract raw_text + domain-agnostic CandidateProfile
    Parser-->>API: CandidateProfileData
    API->>DB: Persist Resume + CandidateProfile scoped to user_id
    API-->>UI: Return editable profile
    User->>UI: Edit titles, credentials, or locations
    UI->>API: PUT /api/v1/profiles/{id}
    API->>DB: Save updated profile_json
    User->>UI: Score Resume against Target JD
    UI->>API: POST /api/v1/resumes/{id}/ats-score
    API->>ATS: Compute keyword, section, impact, hygiene scores
    ATS-->>UI: AtsScoreReport 0-100 + missing keywords
```

## 3. Scrollable Job List Refresh & Deterministic 3-Gate Evaluation

```mermaid
sequenceDiagram
    actor User
    participant UI as Scrollable Job Feed
    participant API as FastAPI Jobs
    participant Providers as Multi-Provider Ingestion
    participant Trust as BaseTrustScorer
    participant Matcher as Deterministic 3-Gate Matcher
    participant DB as Postgres Store

    User->>UI: Open Feed and filter by India/Remote + Domain
    UI->>API: GET /api/v1/jobs?page=1&domain=...
    API->>DB: Query canonical_jobs + job_evaluations for user_id
    API-->>UI: Paginated scrollable job cards
    User->>UI: Click Refresh Providers
    API->>Providers: Fetch configured India + Global providers
    Providers->>DB: Log usage in provider_usage_logs
    Providers->>Trust: Run NoOpTrustScorer Build 1 / Scam+JobShield Build 2
    Providers->>DB: Deduplicate and upsert canonical_jobs
    API->>Matcher: Evaluate Gate 1 Profile -> Gate 2 Hard Filters -> Gate 3 Relevance/ATS
    Matcher->>DB: Persist job_evaluations for user_id
    API-->>UI: Updated scrollable feed
```

## 4. Adzuna Salary Estimate Lookup & Usage Dashboard

```mermaid
flowchart TD
    CARD["Job Card / Role Lookup"] --> SAL_API["GET /api/v1/salary"]
    SAL_API --> CACHE["Check 7-day salary_estimates_cache"]
    CACHE -->|"Hit"| RETURN_C["Return Cached Estimate cached=true"]
    CACHE -->|"Miss"| CHECK_Q["Check Adzuna Monthly Usage < Hard Cap"]
    CHECK_Q -->|"Under Cap"| ADZ["Fetch Adzuna Estimate + Log Live Call"]
    ADZ --> SAVE_C["Store in Cache + Return"]
    CHECK_Q -->|"Cap Reached"| FALLBACK["Compute Fallback Range from canonical_jobs"]
    DASH["Usage Dashboard /usage"] --> USAGE_API["GET /api/v1/usage"]
    USAGE_API --> LOGS["Aggregate Daily/Monthly Calls + Cache Ratio"]
```

## 5. Application Tracking & Scheduled Delta Alerts

```mermaid
sequenceDiagram
    participant Sched as APScheduler
    participant API as JobRadar Services
    participant DB as Postgres Store
    actor User

    Sched->>API: Run enabled preset schedule
    API->>DB: Fetch new postings + deterministic evaluations
    API->>DB: Insert unseen strong_match rows into alert_deliveries
    User->>API: Open Alert Inbox and click Save to Tracker
    API->>DB: Create Application with JD + ATS score snapshot
    User->>API: Move Application across Saved -> Applied -> Interviewing -> Offer
    API->>DB: Update status and timestamp
```
