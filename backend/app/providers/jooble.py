"""Jooble job search provider for broad India all-domain and global roles.

Purpose: Fetches postings via Jooble POST API covering Indian teaching, HR, finance,
healthcare, operations, and corporate roles.
Inputs: ProviderQuery, httpx.AsyncClient, and JOOBLE_API_KEY from Settings.
Outputs: RawJobPayload items normalized into CanonicalJobDraft.
Architecture role: India all-domain provider documented in docs/PROVIDERS.md.
"""

from __future__ import annotations

from datetime import datetime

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


class JoobleProvider(BaseJobProvider):
    """Jooble REST job search connector."""

    name = "jooble"
    display_name = "Jooble"
    coverage = "India + Global"
    domains = "All (Teaching, HR, Finance, Ops, Tech)"
    requires_api_key = True
    monthly_quota = None

    def is_configured(self, settings: Settings) -> bool:
        """Return True when JOOBLE_API_KEY is set."""
        return bool(settings.env.jooble_api_key.strip())

    async def fetch_jobs(
        self,
        query: ProviderQuery,
        client: httpx.AsyncClient,
        settings: Settings,
    ) -> list[RawJobPayload]:
        """POST search query to Jooble REST endpoint."""
        if not self.is_configured(settings):
            return []

        api_key = settings.env.jooble_api_key.strip()
        url = f"https://jooble.org/api/{api_key}"
        body = {
            "keywords": query.keywords.strip(),
            "location": query.location.strip() or ("India" if query.country == "in" else ""),
            "page": str(query.page),
        }
        response = await client.post(
            url,
            json=body,
            headers={"User-Agent": DEFAULT_USER_AGENT},
        )
        if response.status_code >= 400:
            raise ProviderFetchError(
                f"Jooble HTTP {response.status_code}",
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
                    external_id=str(item.get("id") or item.get("link", "")),
                    source_url=str(item.get("link", "")),
                    payload=item_copy,
                )
            )
        return payloads

    def normalize(self, raw: RawJobPayload) -> CanonicalJobDraft:
        """Normalize a Jooble posting into CanonicalJobDraft."""
        p = raw.payload
        title = str(p.get("title", "")).strip()
        company = str(p.get("company", "")).strip() or "Unknown Employer"
        location = str(p.get("location", "")).strip()
        description = strip_html(str(p.get("snippet", "")))
        default_country = str(p.get("_country", "in"))
        country, state, city = extract_location_parts(location, default_country=default_country)
        work_mode = detect_work_mode(location, title, description)
        loc_key = "remote" if work_mode == "remote" else (city or location or country)

        posted_at: datetime | None = None
        updated = p.get("updated")
        if isinstance(updated, str) and updated:
            try:
                posted_at = datetime.fromisoformat(updated.replace("Z", "+00:00"))
            except ValueError:
                posted_at = None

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
            employment_type=str(p.get("type", "full_time") or "full_time").lower(),
            description_text=description,
            is_agency=detect_agency(company, description),
            posted_at=posted_at,
        )
