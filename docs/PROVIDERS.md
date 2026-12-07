> **Docs**: [README](../README.md) | [PRD](./PRD.md) | [TRD](./TRD.md) | [DESIGN](./DESIGN.md) | [ARCHITECTURE](./ARCHITECTURE.md) | [FLOWS](./FLOWS.md) | [UI-SPEC](./UI-SPEC.md) | [PROVIDERS](./PROVIDERS.md) | [CODEBASE_MAP](./CODEBASE_MAP.md) | [DECISIONS](./DECISIONS.md) | [GUARDRAILS](./GUARDRAILS.md) | [TESTS-INSTRUCTIONS](./TESTS-INSTRUCTIONS.md) | [TASKS](./TASKS.md)

# Job & Salary Providers Specification (PROVIDERS)

JobRadar aggregates diverse, authorized job and salary data sources to cover **India onsite/hybrid roles across all domains** (teaching, academia/professors, HR, finance, operations, healthcare, government/PSU, tech) and **global remote roles**.

Direct scraping of login-walled or anti-bot-protected sites (LinkedIn, Indeed, Glassdoor, Naukri login walls) is strictly prohibited.

---

## 1. Provider Catalog & Quotas

| Provider | Coverage | Domains | Auth / Key Env Vars | Free-Tier Limits | Caching Policy | Terms / Notes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Adzuna** | India (`in`) + Global | All domains (Education, HR, Finance, Healthcare, Tech, Ops) | `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | **1,000 calls/month** (free tier); burst rate limited | Search pages: **6h TTL**; Salary estimates (`/history`, histogram): **7d TTL** | Powers both job search and **salary estimates**. Attribution link to Adzuna posting required; hard monthly stop at configured cap (default 950/1,000 reserve). |
| **Jooble** | India + Global | All domains (Teaching, HR, Admin, Sales, Tech) | `JOOBLE_API_KEY` | Free API key subject to fair-use / per-key quota | Search pages: **6h TTL** | POST REST API (`https://jooble.org/api/{key}`). Preserve direct external link & source attribution. |
| **Careerjet** | India (`en_IN`) + Global | All domains | `CAREERJET_AFFID` (affiliate/partner ID) | Free public/partner rate-limited access | Search pages: **6h TTL** | Requires passing `user_ip` / `user_agent` context cleanly and preserving `url` attribution. |
| **Public India RSS / Feeds** | India | Academia/Universities, Govt/PSU, Research, Regional | None (configured feed URLs in `config.yaml`) | Polite polling (>= 6h interval) | Feed cache: **6h TTL** | User-extensible Atom/RSS/JSON feed adapter for public university faculty boards and PSU/NCS-compatible open feeds. |
| **Greenhouse** | Global + India offices | Tech, Product, Ops, People/HR | None (public JSON board API) | Polite concurrency (`<= 3` concurrent, `15s` timeout) | Board snapshot: **4h TTL** | `boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true` for configured company tokens. |
| **Lever** | Global + India offices | Tech, Product, Ops, People/HR | None (public JSON postings API) | Polite concurrency | Board snapshot: **4h TTL** | `api.lever.co/v0/postings/{company}?mode=json`. |
| **Ashby** | Global + India offices | Tech, Product, GTM, People/HR | None (public posting API) | Polite concurrency | Board snapshot: **4h TTL** | `api.ashbyhq.com/posting-api/job-board/{board}`. |
| **SmartRecruiters** | Global + India offices | Enterprise, Retail, Finance, HR, Tech | None (public postings API) | Polite concurrency | Board snapshot: **4h TTL** | `api.smartrecruiters.com/v1/companies/{company}/postings`. |
| **Workable** | Global + India offices | Multi-industry SMB/Mid-market | None (public widget/board API) | Polite concurrency | Board snapshot: **4h TTL** | `apply.workable.com/api/v3/accounts/{company}/jobs`. |
| **Remotive** | Global Remote | Tech, Design, Marketing, Support, HR, Ops | None (public JSON API) | Polite polling (<= 4 calls/day recommended by Remotive) | Feed cache: **6h TTL** | Respect Remotive attribution and polling etiquette. |
| **Arbeitnow** | Europe + Global Remote | Tech, Ops, Business | None (public JSON API) | Polite polling | Feed cache: **6h TTL** | `arbeitnow.com/api/job-board-api`. |
| **RemoteOK** | Global Remote | Tech, Product, Support, Ops | None (public JSON feed) | Polite polling; requires `User-Agent` | Feed cache: **6h TTL** | Preserve direct apply/source link & attribution. |
| **WeWorkRemotely RSS** | Global Remote | Engineering, Design, Product, Support, Teaching/Ops | None (public RSS) | Polite polling | Feed cache: **6h TTL** | Public RSS feeds per category. |
| **HN Who's Hiring** | Global Remote + Hubs | Startup Engineering, Product, Design | None (Algolia HN Search API) | Standard Algolia public rate limits | Monthly thread cache: **12h TTL** | Parses latest monthly "Ask HN: Who is hiring?" comments. |
| **USAJobs** | US / Remote | Govt, Research, Policy, Tech | `USAJOBS_API_KEY`, `USAJOBS_USER_AGENT` (optional) | Public federal API limits | Search cache: **6h TTL** | Optional for global/US-eligible remote or research postings. |
| **Optional BYOK Search (JSearch / SerpApi)** | India + Global | All domains (broad discovery) | `JSEARCH_API_KEY` or `SERPAPI_API_KEY` | Per-plan monthly quota (e.g., 100–500 free searches/month) | Search cache: **12h TTL** | Disabled unless user supplies BYOK key in `.env` and enables in `config.yaml`. |

---

## 2. Quota Governance & Usage Dashboard Rules

1. **Every External Call Logged**: All live HTTP calls made by job or salary providers MUST write a row to `provider_usage_logs` (`provider_name`, `endpoint_kind`, `user_id`, `status_code`, `cached`, `called_at`).
2. **Adzuna 1,000 Calls/Month Protection**:
   - Monthly call count is computed over the rolling calendar month (`UTC` or configured billing window).
   - Default soft warning threshold: **80%** (`800/1,000`); default hard safety stop: **95%** (`950/1,000`) to prevent surprise overages or sudden mid-workflow cutoffs (configurable in `config.yaml`).
   - Cache hits (`salary_estimates_cache` and cached search queries) return `cached = True` and DO NOT increment live quota usage.
3. **Salary Estimate Strategy**:
   - Adzuna salary estimates are normalized by `(country, normalized_role_key, location_key)` and cached for `7 days`.
   - When Adzuna salary quota is exhausted or unconfigured, JobRadar falls back to disclosed salary statistics computed deterministically from matching `canonical_jobs` postings in Postgres and marks the estimate source transparently (`adzuna_estimate` vs. `posting_range_fallback` vs. `unavailable`).
4. **Usage Dashboard Transparency**:
   - The `/usage` dashboard shows per-provider calls used today, calls used this month, configured monthly quota, cache hit ratio, last error/status, and remaining budget.

---

## 3. Prohibited Sources & Compliance

- **No Walled Scraping**: LinkedIn, Indeed, Glassdoor, Monster/Foundit private endpoints, and Naukri anti-bot-protected pages MUST NOT be scraped.
- **Attribution**: Every job card and detail drawer MUST preserve and display the source provider name and canonical posting link.
- **No Credential Leakage**: Provider keys MUST reside strictly in `.env` and never appear in logs, exports, or frontend payloads.
