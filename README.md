> **Docs**: [README](./README.md) | [PRD](./docs/PRD.md) | [TRD](./docs/TRD.md) | [DESIGN](./docs/DESIGN.md) | [ARCHITECTURE](./docs/ARCHITECTURE.md) | [FLOWS](./docs/FLOWS.md) | [UI-SPEC](./docs/UI-SPEC.md) | [PROVIDERS](./docs/PROVIDERS.md) | [CODEBASE_MAP](./docs/CODEBASE_MAP.md) | [DECISIONS](./docs/DECISIONS.md) | [GUARDRAILS](./docs/GUARDRAILS.md) | [TESTS-INSTRUCTIONS](./docs/TESTS-INSTRUCTIONS.md) | [TASKS](./docs/TASKS.md)

# Job Radar

Self-hostable, MIT-licensed job discovery, deterministic ATS scoring, scam filtering, salary estimation, and application tracking web app built with **FastAPI**, **PostgreSQL**, and **React + Vite**.

---

## Features

- **Local Multi-Account Auth**: Built-in Email + Password accounts (`hashlib.scrypt` + `HttpOnly` JWT cookies + CSRF protection) — zero external OAuth setup required.
- **Resume Parsing & LinkedIn-Style Profile**: Upload `.pdf`, `.docx`, `.txt`, or `.md` resumes to auto-populate Summary, Phone (with country-code flag selector), Links (with username-to-URL confirmation), Skills, Multi-Line Education, Certifications & Licenses, Preferred Countries/Cities, and suggested Job Titles.
- **One-Click Precision Job Scan & Filters**: Aggregates configured India and global remote feeds (`Remotive`, `Arbeitnow`, `RemoteOK`, Greenhouse/Lever/Ashby/SmartRecruiters/Workable, public India RSS, plus optional Adzuna/Jooble/Careerjet/USAJobs/JSearch/SerpApi), deduplicates postings, and filters with LinkedIn-style facets (`Date Posted`, `Experience Level`, `Job Type`, multi-select `Work Modes`, `Domain`, `Min Salary`, `Direct Employers Only`).
- **Deterministic ATS + Optional Free-Tier LLM Judge**: Scores `REL %` and `ATS %` deterministically without hiding rejected audit telemetry; optional free-tier LLM router (`NVIDIA Build` -> `Google Gemini` -> `OpenRouter`).
- **Zero-ML Scam Filtering**: Rule-based trust scoring (`trust_score` and flagged red flags) on every posting.
- **Application Tracker & Job Alerts**: Kanban + Table tracker (`Saved`, `Applied`, `Interviewing`, `Offer`, `Rejected`, `Archived`) with scrollable columns and plain-English scheduled Job Alerts (`Daily`, `Twice Daily`, `Weekly`).
- **API Usage & Quota Dashboard**: Live call tracking and hard quota stops (e.g., Adzuna `1,000 calls/month` protection + `7-day` salary cache).

---

## Prerequisites

- **Python** `3.12` (or `>=3.12,<3.14`)
- **Node.js** `18+` and `npm`
- **Docker** (recommended for PostgreSQL 16 via `docker-compose.yml`), **or** any reachable PostgreSQL 16 / Supabase database URL

---

## Self-Hosting Quick Start

### 1. Clone the repository

```bash
git clone https://github.com/devy52/JobRadar.git
cd JobRadar
```

### 2. Configure environment variables (`.env`)

Copy `.env.example` to `.env` and set a strong `APP_SECRET_KEY` (all API keys below it are optional — keyless feeds and deterministic ATS scoring work out of the box):

```bash
# Linux / macOS
cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

```powershell
# Windows PowerShell
Copy-Item .env.example .env
py -c "import secrets; print(secrets.token_urlsafe(48))"
```

Paste the generated key into `.env` for `APP_SECRET_KEY=...`. If using an external Postgres or Supabase instance instead of the included Docker Compose database, update `DATABASE_URL=postgresql+asyncpg://...` in `.env`.

### 3. Start PostgreSQL

```bash
docker compose up -d postgres
```

Wait until Postgres is healthy (`docker compose ps`).

### 4. Set up and start the Backend (`http://localhost:8000`)

**Linux / macOS:**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
alembic -c backend/alembic.ini upgrade head
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

**Windows (PowerShell):**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

> **Note:** If port `8000` is already taken on your machine, start uvicorn with `--port 8001` and set `VITE_BACKEND_URL=http://127.0.0.1:8001` before starting the frontend in Step 5.

### 5. Install and start the Frontend (`http://localhost:5173`)

Open a second terminal:

```bash
npm --prefix frontend install
npm --prefix frontend run dev
```

*(Windows PowerShell custom backend port example: `$env:VITE_BACKEND_URL="http://127.0.0.1:8001"; npm --prefix frontend run dev`)*

Open **http://localhost:5173/** in your browser.

---

## First-Run Walkthrough

1. **Create Account**: Register a local email and password on `/auth` (create multiple isolated local accounts anytime).
2. **Profile Tab (`/profile`)**:
   - Upload your `.pdf`, `.docx`, `.txt`, or `.md` resume.
   - Review extracted **Summary**, **Links**, **Target Job Titles** (click suggested title pills to add), **Education**, **Certifications**, **Skills**, and **Work Modes**.
   - Expand **Advanced Settings** if you want to filter preferred countries or toggle global remote tech feeds (`Remotive`, `Arbeitnow`, `RemoteOK`).
   - Click **Save Profile & Sync Job Search**.
3. **Jobs Tab (`/jobs`)**:
   - Click **Scan & Match Jobs** to ingest from active providers and rank postings (`REL %` and `ATS %`).
   - Click any job card to inspect full descriptions, matched/missing terms, trust flags, Adzuna/fallback salary estimates, or save to your Tracker.
4. **Tracker Tab (`/tracker`)**: Manage applications across Kanban or Table views and enable plain-English **Job Alerts**.
5. **System Tab (`/system`)**: Check provider configuration status, trigger manual ingestion, and monitor API quota usage.

---

## Optional Environment Variables (`.env`)

Job Radar runs cleanly with **zero external API keys** using public RSS feeds, `Remotive`, `Arbeitnow`, `RemoteOK`, ATS company boards (`Greenhouse`, `Lever`, `Ashby`, `SmartRecruiters`, `Workable`), and deterministic ATS/scam scoring. Add keys to `.env` to unlock extra sources or LLM judging:

| Variable | Purpose | Required? |
| :--- | :--- | :--- |
| `APP_SECRET_KEY` | Signs local session JWT cookies | Yes |
| `DATABASE_URL` | PostgreSQL async SQLAlchemy URL | Yes |
| `NVIDIA_API_KEY` | Free-tier LLM Gate 4 judge (primary) | Optional |
| `GEMINI_API_KEY` | Free-tier LLM Gate 4 judge (fallback) | Optional |
| `OPENROUTER_API_KEY` | Free-tier LLM Gate 4 judge (fallback) | Optional |
| `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | Adzuna India/Global jobs & market salary estimates (`1,000 calls/mo`) | Optional |
| `JOOBLE_API_KEY` | Jooble multi-domain job search | Optional |
| `CAREERJET_AFFID` | Careerjet affiliate job search | Optional |
| `USAJOBS_API_KEY`, `USAJOBS_USER_AGENT` | USAJobs federal/research feed | Optional |
| `JSEARCH_API_KEY` / `SERPAPI_API_KEY` | Optional BYOK search aggregators | Optional |

Provider quotas, cache TTLs, and company board tokens are configured in [config.yaml](./config.yaml). See [PROVIDERS.md](./docs/PROVIDERS.md) for source details.

---

## Stopping Services

- Stop Frontend & Backend terminals with `Ctrl+C`.
- Stop PostgreSQL without deleting saved data:

```bash
docker compose stop postgres
```

---

## Running Tests & Production Frontend Build

```bash
# Backend static checks, precision evals, and unit/API tests (from repo root with .venv)
python -m ruff check backend evals
python -m pyright
python evals/run_precision_eval.py
python -m pytest backend/tests -v

# Frontend typecheck, Vitest suite, and production bundle
npm --prefix frontend run typecheck
npm --prefix frontend test -- --run
npm --prefix frontend run build
```

Production static assets are emitted to `frontend/dist/`.

---

## Documentation & License

- Detailed architecture, product requirements, decisions (`ADR-001`–`ADR-015`), and provider notes live in [`docs/`](./docs/TASKS.md) (see the links in the top banner).
- Released under the [MIT License](./LICENSE).
