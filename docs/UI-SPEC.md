> **Docs**: [README](../README.md) | [PRD](./PRD.md) | [TRD](./TRD.md) | [DESIGN](./DESIGN.md) | [ARCHITECTURE](./ARCHITECTURE.md) | [FLOWS](./FLOWS.md) | [UI-SPEC](./UI-SPEC.md) | [PROVIDERS](./PROVIDERS.md) | [CODEBASE_MAP](./CODEBASE_MAP.md) | [DECISIONS](./DECISIONS.md) | [GUARDRAILS](./GUARDRAILS.md) | [TESTS-INSTRUCTIONS](./TESTS-INSTRUCTIONS.md) | [TASKS](./TASKS.md)

# UI Specification (UI-SPEC) — JobRadar

## 1. Navigation & Global Shell

- **Visual System**: NothingOS monochrome obsidian design (`#000000` dot-matrix canvas, `#111111` widget cards, crisp hairline borders, white primary pills, `DotGothic16` display headings, `JetBrains Mono` labels, and `#D71921` accent dots/actions).
- **Top Header Bar**:
  - Workspace indicator (`WORKSPACE // <user>`), active username/email, and `Switch Account` / `Sign Out` controls.
- **4 Primary Sidebar Tabs**:
  - `/jobs` — **Jobs** (default landing route: one-click `Scan & Match Jobs`, autocomplete filter bar, inline Search Filters & Presets drawer, verdict tabs, job cards + detail drawer)
  - `/profile` — **Profile** (segmented `Profile` | `Resumes & ATS` view: resume uploader + auto-parsed bubble/dropdown form, collapsible `Advanced Settings`, `Save & Sync Job Search`, and ATS Scorer workbench)
  - `/tracker` — **Tracker** (segmented `Applications` Kanban/List | `Alerts` schedule & inbox with unread counter badge)
  - `/system` — **System** (bottom utility tab housing **Data Providers** status/manual ingestion and **API Usage & Quotas**)

## 2. Key Screen Contracts

### 2.1 Local Sign-In / Create Account (`/auth`)
- Clean tabbed **Sign In / Create Account** form (`email`, `display_name` when registering, `password`).
- Brief local multi-account note explaining users can create and switch between 2–3+ isolated local accounts in seconds with zero external OAuth setup.

### 2.2 Jobs Feed & One-Click Scan (`/jobs`)
- **Guided First-Run State**: When no active resume exists, displays a clear step-by-step banner (`Step 1: Upload Resume in Profile` -> `Step 2: Scan & Match Jobs`).
- **One-Click `Scan & Match Jobs`**: Calls `POST /api/v1/jobs/scan` using active Profile/Preset filters to ingest from configured providers and score/rank matches in one step.
- **LinkedIn-Style Filter Strip & Autocomplete**: Type-to-filter autocomplete on `Search` and `Location / City`, paired with `Date Posted`, `Experience Level`, `Job Type`, `On-site / Remote`, `Domain`, `Min Salary`, `Direct Employers Only`, and `Sort` controls, plus a collapsible inline **Search Filters & Presets** drawer.
- **Verdict Tabs, Clickable Job Cards & Full-Action Drawer**: `All Jobs`, `Strong Match`, `Stretch`, `Rejected (Audit)`, `Unevaluated`; clicking anywhere on a job card opens a slide-over detail drawer carrying all card actions (`Save to Tracker`, disclosed salary / `Estimate Salary (Adzuna)`, external `Apply` links) alongside trust & REL/ATS breakdowns.

### 2.3 Candidate Profile & Resume Workbench (`/profile`)
- **Core Profile**: Resume dropzone + version cards (`Re-parse`, `Activate`, `Delete`) + structured cards including **Links & Profiles** (auto-parsed + manual + username confirmation prompt), **LinkedIn-style Education & Degrees** (`School`, `Degree`, `Field of Study`, `Start/End Year`, `Grade`), **LinkedIn-style Certifications & Licenses** (`Name`, `Issuing Organization`, `Issue/Expiration Dates`, `Credential ID`, `Credential URL`), interactive **type-to-filter** bubble tags (`Target Job Titles` + one-click **Suggested Job Titles**, `Key Skills`, `Preferred Cities`, `Languages`), and Expected Salary.
- **Collapsible `Advanced Settings`** (collapsed by default): `Seniority Tier`, `Preferred Countries` multi-select dropdown, `Employment Types`, `Notice Period`, and `Include Global Remote Tech Feeds (Remotive, Arbeitnow, RemoteOK): YES / NO`.
- **`Resumes & ATS` Sub-Tab**: Resume version switcher (`Activate`, `Delete`) and deterministic JD **ATS Scorer** workbench.

### 2.4 Tracker & Job Alerts (`/tracker`) and System (`/system`)
- **`/tracker`**: Compact-height Kanban columns that grow with items and scroll past `540px` (`Saved`, `Applied`, `Interviewing`, `Offer`, `Rejected`, `Archived`) + Table mode, paired with a plain-English **Job Alerts** sub-tab (frequency picker: Daily at 9:00 AM, Twice Daily, Every Monday; Pause/Resume, Check Now, and New Match notifications without raw cron/webhook clutter).
- **`/system`**: Provider readiness cards, optional manual ingestion, and **Adzuna** `1,000/mo` quota progress bar & call telemetry table.

## 3. Empty, Loading & Degradation States

- **No Resume Uploaded**: Feed still allows browsing raw/filtered jobs, while displaying a clear banner prompting resume upload for ATS and relevance scoring.
- **Adzuna Quota Reached**: Salary estimate pill switches cleanly to `Posting Range Estimate` (or `Estimate Unavailable`) with tooltip pointing to `/usage`.
- **Zero Matches**: Shows counts rejected by hard filters vs. missing credentials and links directly to `Stretch` / `Rejected` audit tabs.
