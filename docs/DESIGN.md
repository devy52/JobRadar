> **Docs**: [README](../README.md) | [PRD](./PRD.md) | [TRD](./TRD.md) | [DESIGN](./DESIGN.md) | [ARCHITECTURE](./ARCHITECTURE.md) | [FLOWS](./FLOWS.md) | [UI-SPEC](./UI-SPEC.md) | [PROVIDERS](./PROVIDERS.md) | [CODEBASE_MAP](./CODEBASE_MAP.md) | [DECISIONS](./DECISIONS.md) | [GUARDRAILS](./GUARDRAILS.md) | [TESTS-INSTRUCTIONS](./TESTS-INSTRUCTIONS.md) | [TASKS](./TASKS.md)

# Detailed Design Document (DESIGN) — JobRadar

## 1. Local Multi-Account Auth & Isolation

- Authentication uses local Email + Password registration/login backed by Python stdlib `hashlib.scrypt` salted password hashing so users can run JobRadar locally with 2–3+ isolated accounts and zero external OAuth setup.
- On register or login, a signed `HttpOnly` JWT cookie (`jobradar_session`) + double-submit CSRF token (`jobradar_csrf`) authenticate subsequent API calls.
- Every user-owned entity enforces `user_id == current_user.id` at the service/repository layer.

## 2. Lightweight Deterministic Resume Parser (No Docling)

Docling is explicitly excluded to keep self-hosting lean and fast.

1. **Text Extraction (`resume_parser.py`)**:
   - `.pdf`: `pymupdf` (`fitz`) extracts ordered text blocks per page.
   - `.docx`: `python-docx` extracts paragraphs and table cells in reading order.
   - `.txt` / `.md`: UTF-8 decode.
   - Rejects files `> 5 MB` or unsupported extensions with explicit HTTP `400`/`422` errors.
2. **Domain-Agnostic `CandidateProfileData` Extraction**:
   - **Section Parser**: Identifies standard headings (`Summary`, `Experience`, `Education`, `Skills`, `Certifications`, `Publications`, `Teaching`, `Projects`).
   - **Experience Estimator**: Parses month/year and year-year ranges (`2019 - Present`, `Jul 2020 - Dec 2023`) plus explicit `"X+ years"` statements.
   - **Multi-Domain Lexicon**: Recognizes credentials & skills across **Education/Academia** (`PhD`, `M.Phil`, `UGC NET`, `CSIR NET`, `SET`, `B.Ed`, `M.Ed`, `CTET`, `CBSE`, `ICSE`, `Assistant Professor`, `Associate Professor`, `Lecturer`, `Curriculum Design`, `Scopus`, `NAAC`), **HR** (`HRBP`, `SHRM`, `Talent Acquisition`, `Payroll`, `Statutory Compliance`, `POSH`, `Workday`, `SAP SuccessFactors`, `Keka`, `Darwinbox`), **Finance/Ops/Healthcare** (`CA`, `CMA`, `CFA`, `CPA`, `GST`, `TDS`, `Tally`, `SAP FICO`, `Supply Chain`, `Six Sigma`, `MBBS`, `MD`, `B.Pharm`, `Clinical Research`), and **Tech** (`Python`, `FastAPI`, `React`, `TypeScript`, `PostgreSQL`, `SQL`, `Docker`, `AWS`, `Kubernetes`).
   - **Location & Work Mode Signals**: Extracts India cities/states (`Bengaluru`, `Mumbai`, `Delhi`, `NCR`, `Gurugram`, `Noida`, `Hyderabad`, `Pune`, `Chennai`, `Kolkata`, `Ahmedabad`, `Jaipur`, `Kochi`, `India`) and `Remote`/`Hybrid`/`Onsite`.

## 3. Deterministic ATS Scorer (`ats_scorer.py`)

Scores a resume against a target job description (`0–100`) deterministically:
- **Keyword & Credential Coverage (`55%`)**: Required terms weighted `2x` vs. preferred terms; extracts normalized domain credentials and JD terms when explicit term lists are omitted.
- **Section Completeness (`20%`)**: Checks `Experience`, `Education`, `Skills`/`Publications`, and `Summary`.
- **Quantified Impact Signals (`15%`)**: Counts metric-backed lines (percentages, currency figures, headcount/student/SLA numbers).
- **Parseability & Hygiene (`10%`)**: Word count bounds, contact signals, bullet formatting.
- Outputs `overall_score`, `grade` (`strong` >= 75, `moderate` >= 50, `weak` < 50), `subscores`, `matched_keywords`, `missing_required_keywords`, `missing_preferred_keywords`, `formatting_warnings`, and `recommendations`.

## 4. Scrollable Job List, Precision Matching & Free-Tier LLM Router

1. **Deterministic Hard Gates + ATS/Keyword Scoring**: Filters by domain, India city/state or global remote, work mode, salary floor/undisclosed policy, excluded keywords/companies, agency exclusion, and mandatory credentials.
2. **Lightweight `httpx` Free-Tier LLM Router (`llm_router.py`)**:
   - **NVIDIA Build (NIM)** primary (`https://integrate.api.nvidia.com/v1`, `meta/llama-3.3-70b-instruct`) -> **Google Gemini Free** (`gemini-2.5-flash`) -> **OpenRouter** (`meta-llama/llama-3.3-70b-instruct:free`).
   - **Fireworks AI** is permanently excluded and rejected on config load.
   - Bounded retries on HTTP `429`/`5xx`/timeouts and automatic failover down `primary -> fallbacks[]`.
   - If no LLM keys are configured, matching gracefully completes deterministically without errors.

## 5. Trust & Scam Detection Roadmap (`Phase 1 -> Phase 5 -> Phase 6`)

- **Phase 1**: `BaseTrustScorer` interface with `NoOpTrustScorer` (`scam_detection.ml_classifier_enabled = false`).
- **Phase 5 (Deterministic Scam-Rules Engine — Zero AI/ML)**: Deterministic heuristics checking upfront-fee scams, disposable contact traps, domain mismatches, and unrealistic salary anomalies. ML scam classifier permanently dropped.
- **Phase 6 (Final Phase — Companion JobShield Integration)**: External JobShield trust-scoring client plugged into `BaseTrustScorer`.

## 6. `config.yaml` Schema (Illustrative)

```yaml
app:
  name: "JobRadar"
  env: "development"
  frontend_origin: "http://localhost:5173"
  max_upload_bytes: 5242880

auth:
  session_cookie_name: "jobradar_session"
  csrf_cookie_name: "jobradar_csrf"
  session_ttl_hours: 168
  cookie_secure: false

providers:
  adzuna:
    monthly_quota: 1000
    soft_warn_pct: 80
    hard_stop_pct: 95
    search_cache_ttl_hours: 6
    salary_cache_ttl_hours: 168

scoring:
  ats_weights:
    keywords: 0.55
    sections: 0.20
    impact: 0.15
    hygiene: 0.10
  default_strong_match_threshold: 80

scam_detection:
  ml_classifier_enabled: false # Strictly deterministic rules only; ML classifier dropped

trust:
  scorer: "noop" # Phase 5: "scam_rules", Phase 6 (Final): "jobshield"

llm:
  enabled: true
  request_timeout_seconds: 45
  max_retries_per_provider: 2
  prohibited_providers:
    - fireworks
```
