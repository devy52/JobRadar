"""Careerjet public search API provider for India (en_IN) and global all-domain jobs.

Purpose: Queries Careerjet public search API for India and global jobs across all professions.
Inputs: ProviderQuery, httpx.AsyncClient, and CAREERJET_AFFID from Settings.
Outputs: RawJobPayload items normalized into CanonicalJobDraft.
Architecture role: India all-domain provider documented in docs/PROVIDERS.md.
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

CAREERJET_SEARCH_URL = "https://public.api.careerjet.net/search"


class CareerjetProvider(BaseJobProvider):
    """Careerjet public search API connector."""

    name = "careerjet"
    display_name = "Careerjet"
    coverage = "India (en_IN) + Global"
    domains = "All"
    requires_api_key = True
    monthly_quota = None

    def is_configured(self, settings: Settings) -> bool:
        """Return True when CAREERJET_AFFID is configured."""
        return bool(settings.env.careerjet_affid.strip())

    async def fetch_jobs(
        self,
        query: ProviderQuery,
        client: httpx.AsyncClient,
        settings: Settings,
    ) -> list[RawJobPayload]:
        """Query Careerjet API using locale en_IN for India or en_US otherwise."""
        if not self.is_configured(settings):
            return []

        locale = "en_IN" if (query.country or "in").lower() == "in" else "en_US"
        params: dict[str, str | int] = {
            "affid": settings.env.careerjet_affid.strip(),
            "locale_code": locale,
            "keywords": query.keywords.strip(),
            "location": query.location.strip(),
            "page": query.page,
            "pagesize": query.results_per_page,
            "user_ip": "127.0.0.1",
            "user_agent": DEFAULT_USER_AGENT,
        }
        response = await client.get(
            CAREERJET_SEARCH_URL,
            params=params,
            headers={"User-Agent": DEFAULT_USER_AGENT},
        )
        if response.status_code >= 400:
            raise ProviderFetchError(
                f"Careerjet HTTP {response.status_code}",
                status_code=response.status_code,
            )
        data = response.json()
        jobs = data.get("jobs") or []
        payloads: list[RawJobPayload] = []
        for item in jobs:
            if not isinstance(item, dict):
                continue
            item_copy = dict(item)
            item_copy["_country"] = query.country
            payloads.append(
                RawJobPayload(
                    provider_name=self.name,
                    external_id=str(item.get("url", "")),
                    source_url=str(item.get("url", "")),
                    payload=item_copy,
                )
            )
        return payloads

    def normalize(self, raw: RawJobPayload) -> CanonicalJobDraft:
        """Normalize a Careerjet job into CanonicalJobDraft."""
        p = raw.payload
        title = str(p.get("title", "")).strip()
        company = str(p.get("company", "")).strip() or "Unknown Employer"
        location = str(p.get("locations", "")).strip()
        description = strip_html(str(p.get("description", "")))
        country, state, city = extract_location_parts(
            location, default_country=str(p.get("_country", "in"))
        )
        work_mode = detect_work_mode(location, title, description)
        loc_key = "remote" if work_mode == "remote" else (city or location or country)

        sal_min = float(p["salary_min"]) if p.get("salary_min") is not None else None
        sal_max = float(p["salary_max"]) if p.get("salary_max") is not None else None
        currency = str(p.get("salary_currency_code") or "") or None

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
            description_text=description,
            is_agency=detect_agency(company, description),
        )
