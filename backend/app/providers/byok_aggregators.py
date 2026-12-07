"""Optional BYOK Google Jobs aggregator providers (JSearch and SerpApi).

Purpose: Provides authorized, ToS-compliant access to Google Jobs aggregated listings
(which legally include postings originating on LinkedIn, Indeed, Glassdoor, Naukri, and
company career pages) without scraping or bypassing anti-bot protections.
Inputs: ProviderQuery, httpx.AsyncClient, and JSEARCH_API_KEY / SERPAPI_API_KEY.
Outputs: RawJobPayload items normalized into CanonicalJobDraft.
Architecture role: Optional BYOK broad-discovery providers documented in docs/PROVIDERS.md.
"""

from __future__ import annotations

import httpx

from app.core.config import Settings
from app.providers.base import (
    DEFAULT_USER_AGENT,
    BaseJobProvider,
    CanonicalJobDraft,
    ProviderFetchError,
    ProviderQuery,
    RawJobPayload,
)
from app.providers.normalization import (
    canonicalize_url,
    classify_domain_category,
    compute_dedup_fingerprint,
    detect_agency,
    detect_work_mode,
    extract_location_parts,
    normalize_title,
    strip_html,
)


class JSearchProvider(BaseJobProvider):
    """JSearch (RapidAPI Google for Jobs) optional BYOK connector."""

    name = "jsearch"
    display_name = "JSearch (Google Jobs BYOK)"
    coverage = "India + Global (surfaces LinkedIn/Indeed/Glassdoor via Google Jobs)"
    domains = "All"
    requires_api_key = True

    def is_configured(self, settings: Settings) -> bool:
        """Return True when JSEARCH_API_KEY is configured."""
        return bool(settings.env.jsearch_api_key.strip())

    async def fetch_jobs(
        self,
        query: ProviderQuery,
        client: httpx.AsyncClient,
        settings: Settings,
    ) -> list[RawJobPayload]:
        """Fetch jobs from JSearch API."""
        if not self.is_configured(settings):
            return []

        search_phrase = " ".join(
            part for part in (query.keywords.strip(), query.location.strip()) if part
        ) or ("jobs in India" if query.country == "in" else "remote jobs")

        response = await client.get(
            "https://jsearch.p.rapidapi.com/search",
            params={"query": search_phrase, "page": str(query.page), "num_pages": "1"},
            headers={
                "X-RapidAPI-Key": settings.env.jsearch_api_key.strip(),
                "X-RapidAPI-Host": "jsearch.p.rapidapi.com",
                "User-Agent": DEFAULT_USER_AGENT,
            },
        )
        if response.status_code >= 400:
            raise ProviderFetchError(
                f"JSearch HTTP {response.status_code}",
                status_code=response.status_code,
            )
        items = response.json().get("data") or []
        return [
            RawJobPayload(
                provider_name=self.name,
                external_id=str(item.get("job_id", "")),
                source_url=str(item.get("job_apply_link", "")),
                payload=dict(item),
            )
            for item in items
            if isinstance(item, dict)
        ]

    def normalize(self, raw: RawJobPayload) -> CanonicalJobDraft:
        """Normalize JSearch job payload."""
        p = raw.payload
        title = str(p.get("job_title", "")).strip()
        company = str(p.get("employer_name", "")).strip() or "Unknown Employer"
        city_part = str(p.get("job_city", "") or "")
        country_part = str(p.get("job_country", "") or "")
        location = ", ".join(part for part in (city_part, country_part) if part)
        description = strip_html(str(p.get("job_description", "")))
        country, state, city = extract_location_parts(location, default_country=country_part)
        is_remote = bool(p.get("job_is_remote"))
        work_mode = "remote" if is_remote else detect_work_mode(location, title, description)
        loc_key = "remote" if work_mode == "remote" else (city or location or country)

        sal_min = float(p["job_min_salary"]) if p.get("job_min_salary") is not None else None
        sal_max = float(p["job_max_salary"]) if p.get("job_max_salary") is not None else None
        currency = str(p.get("job_salary_currency") or "") or None

        return CanonicalJobDraft(
            provider_name=self.name,
            external_id=raw.external_id,
            dedup_fingerprint=compute_dedup_fingerprint(company, title, loc_key),
            canonical_url=canonicalize_url(raw.source_url),
            source_url=raw.source_url,
            company=company,
            title=title,
            normalized_title=normalize_title(title),
            domain_category=classify_domain_category(title, description),
            location=location,
            country=country,
            state_region=state,
            city=city,
            work_mode=work_mode,
            salary_min=sal_min,
            salary_max=sal_max,
            salary_currency=currency,
            employment_type=str(p.get("job_employment_type", "full_time") or "full_time").lower(),
            description_text=description,
            is_agency=detect_agency(company, description),
        )


class SerpApiGoogleJobsProvider(BaseJobProvider):
    """SerpApi Google Jobs optional BYOK connector."""

    name = "serpapi_google_jobs"
    display_name = "SerpApi Google Jobs (BYOK)"
    coverage = "India + Global (surfaces LinkedIn/Indeed/Glassdoor via Google Jobs)"
    domains = "All"
    requires_api_key = True

    def is_configured(self, settings: Settings) -> bool:
        """Return True when SERPAPI_API_KEY is configured."""
        return bool(settings.env.serpapi_api_key.strip())

    async def fetch_jobs(
        self,
        query: ProviderQuery,
        client: httpx.AsyncClient,
        settings: Settings,
    ) -> list[RawJobPayload]:
        """Query SerpApi Google Jobs engine."""
        if not self.is_configured(settings):
            return []

        q_text = query.keywords.strip() or "jobs"
        params: dict[str, str] = {
            "engine": "google_jobs",
            "q": q_text,
            "api_key": settings.env.serpapi_api_key.strip(),
            "gl": (query.country or "in").lower(),
        }
        if query.location.strip():
            params["location"] = query.location.strip()

        response = await client.get(
            "https://serpapi.com/search.json",
            params=params,
            headers={"User-Agent": DEFAULT_USER_AGENT},
        )
        if response.status_code >= 400:
            raise ProviderFetchError(
                f"SerpApi HTTP {response.status_code}",
                status_code=response.status_code,
            )
        results = response.json().get("jobs_results") or []
        payloads: list[RawJobPayload] = []
        for item in results:
            if not isinstance(item, dict):
                continue
            apply_opts = item.get("apply_options") or []
            apply_link = (
                str(apply_opts[0].get("link", ""))
                if apply_opts and isinstance(apply_opts[0], dict)
                else str(item.get("share_link", ""))
            )
            payloads.append(
                RawJobPayload(
                    provider_name=self.name,
                    external_id=str(item.get("job_id", "")),
                    source_url=apply_link,
                    payload=dict(item),
                )
            )
        return payloads

    def normalize(self, raw: RawJobPayload) -> CanonicalJobDraft:
        """Normalize SerpApi Google Jobs entry."""
        p = raw.payload
        title = str(p.get("title", "")).strip()
        company = str(p.get("company_name", "")).strip() or "Unknown Employer"
        location = str(p.get("location", "")).strip()
        description = strip_html(str(p.get("description", "")))
        country, state, city = extract_location_parts(location)
        work_mode = detect_work_mode(location, title, description)
        loc_key = "remote" if work_mode == "remote" else (city or location or country)

        return CanonicalJobDraft(
            provider_name=self.name,
            external_id=raw.external_id,
            dedup_fingerprint=compute_dedup_fingerprint(company, title, loc_key),
            canonical_url=canonicalize_url(raw.source_url),
            source_url=raw.source_url,
            company=company,
            title=title,
            normalized_title=normalize_title(title),
            domain_category=classify_domain_category(title, description),
            location=location,
            country=country,
            state_region=state,
            city=city,
            work_mode=work_mode,
            description_text=description,
            is_agency=detect_agency(company, description),
        )
