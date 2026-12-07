"""Adzuna job search provider covering India (in) all-domain and global roles.

Purpose: Fetches job postings from Adzuna v1 Search API within the 1,000 calls/month quota.
Inputs: ProviderQuery, httpx.AsyncClient, and ADZUNA_APP_ID / ADZUNA_APP_KEY from Settings.
Outputs: RawJobPayload items normalized into CanonicalJobDraft.
Architecture role: Primary India all-domain + salary provider documented in docs/PROVIDERS.md.
"""

from __future__ import annotations

from datetime import UTC, datetime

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

ADZUNA_BASE_URL = "https://api.adzuna.com/v1/api/jobs"
COUNTRY_CURRENCY = {"in": "INR", "us": "USD", "gb": "GBP", "au": "AUD", "ca": "CAD"}


class AdzunaProvider(BaseJobProvider):
    """Adzuna v1 job search connector (1,000 free calls/month)."""

    name = "adzuna"
    display_name = "Adzuna"
    coverage = "India + Global"
    domains = "All (Teaching, HR, Finance, Healthcare, Ops, Tech)"
    requires_api_key = True
    monthly_quota = 1000

    def is_configured(self, settings: Settings) -> bool:
        """Return True when ADZUNA_APP_ID and ADZUNA_APP_KEY are both set."""
        return bool(settings.env.adzuna_app_id.strip() and settings.env.adzuna_app_key.strip())

    async def fetch_jobs(
        self,
        query: ProviderQuery,
        client: httpx.AsyncClient,
        settings: Settings,
    ) -> list[RawJobPayload]:
        """Query Adzuna search API for the requested country, keywords, and location."""
        if not self.is_configured(settings):
            return []

        country = (query.country or "in").lower()
        url = f"{ADZUNA_BASE_URL}/{country}/search/{query.page}"
        params: dict[str, str | int] = {
            "app_id": settings.env.adzuna_app_id.strip(),
            "app_key": settings.env.adzuna_app_key.strip(),
            "results_per_page": query.results_per_page,
            "content-type": "application/json",
        }
        if query.keywords.strip():
            params["what"] = query.keywords.strip()
        if query.location.strip():
            params["where"] = query.location.strip()

        response = await client.get(
            url,
            params=params,
            headers={"User-Agent": DEFAULT_USER_AGENT},
        )
        if response.status_code >= 400:
            raise ProviderFetchError(
                f"Adzuna search HTTP {response.status_code}",
                status_code=response.status_code,
            )

        data = response.json()
        results = data.get("results") or []
        payloads: list[RawJobPayload] = []
        for item in results:
            if not isinstance(item, dict):
                continue
            item_with_country = dict(item)
            item_with_country["_country"] = country
            payloads.append(
                RawJobPayload(
                    provider_name=self.name,
                    external_id=str(item.get("id", "")),
                    source_url=str(item.get("redirect_url", "")),
                    payload=item_with_country,
                )
            )
        return payloads

    def normalize(self, raw: RawJobPayload) -> CanonicalJobDraft:
        """Normalize an Adzuna posting into CanonicalJobDraft."""
        p = raw.payload
        title = str(p.get("title", "")).strip()
        company_obj = p.get("company")
        company = (
            str(company_obj.get("display_name", "")).strip()
            if isinstance(company_obj, dict)
            else ""
        ) or "Unknown Employer"
        loc_obj = p.get("location")
        location = (
            str(loc_obj.get("display_name", "")).strip()
            if isinstance(loc_obj, dict)
            else ""
        )
        description = strip_html(str(p.get("description", "")))
        country_code = str(p.get("_country", "in")).lower()
        country, state, city = extract_location_parts(location, default_country=country_code)
        work_mode = detect_work_mode(location, title, description)
        loc_key = "remote" if work_mode == "remote" else (city or location or country)

        sal_min = float(p["salary_min"]) if p.get("salary_min") is not None else None
        sal_max = float(p["salary_max"]) if p.get("salary_max") is not None else None
        currency = COUNTRY_CURRENCY.get(country_code, "USD") if (sal_min or sal_max) else None

        posted_at: datetime | None = None
        created = p.get("created")
        if isinstance(created, str) and created:
            try:
                posted_at = datetime.fromisoformat(created.replace("Z", "+00:00"))
            except ValueError:
                posted_at = datetime.now(UTC)

        contract_type = str(p.get("contract_type") or p.get("contract_time") or "full_time")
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
            employment_type=contract_type.lower(),
            description_text=description,
            is_agency=detect_agency(company, description),
            posted_at=posted_at,
        )
