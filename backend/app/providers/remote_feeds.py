"""Zero-key global remote job feed providers (Remotive, Arbeitnow, RemoteOK).

Purpose: Fetches global remote postings across tech, operations, HR, support, and business.
Inputs: ProviderQuery and httpx.AsyncClient.
Outputs: RawJobPayload items normalized into CanonicalJobDraft.
Architecture role: Free out-of-the-box global remote providers documented in docs/PROVIDERS.md.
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


class RemotiveProvider(BaseJobProvider):
    """Remotive public remote jobs API connector."""

    name = "remotive"
    display_name = "Remotive"
    coverage = "Global Remote"
    domains = "Tech, Design, HR, Support, Marketing, Ops"
    requires_api_key = False

    def is_configured(self, settings: Settings) -> bool:
        """Remotive requires no API key."""
        return True

    async def fetch_jobs(
        self,
        query: ProviderQuery,
        client: httpx.AsyncClient,
        settings: Settings,
    ) -> list[RawJobPayload]:
        """Fetch global remote jobs from Remotive API."""
        params: dict[str, str | int] = {"limit": query.results_per_page}
        if query.keywords.strip():
            params["search"] = query.keywords.strip()
        response = await client.get(
            "https://remotive.com/api/remote-jobs",
            params=params,
            headers={"User-Agent": DEFAULT_USER_AGENT},
        )
        if response.status_code >= 400:
            raise ProviderFetchError(
                f"Remotive HTTP {response.status_code}",
                status_code=response.status_code,
            )
        jobs = response.json().get("jobs") or []
        return [
            RawJobPayload(
                provider_name=self.name,
                external_id=str(item.get("id", "")),
                source_url=str(item.get("url", "")),
                payload=dict(item),
            )
            for item in jobs
            if isinstance(item, dict)
        ]

    def normalize(self, raw: RawJobPayload) -> CanonicalJobDraft:
        """Normalize Remotive posting."""
        p = raw.payload
        title = str(p.get("title", "")).strip()
        company = str(p.get("company_name", "")).strip() or "Unknown Employer"
        location = str(p.get("candidate_required_location", "Remote")).strip()
        description = strip_html(str(p.get("description", "")))
        country, state, city = extract_location_parts(location, default_country="GLOBAL")

        posted_at: datetime | None = None
        pub = p.get("publication_date")
        if isinstance(pub, str) and pub:
            try:
                posted_at = datetime.fromisoformat(pub.replace("Z", "+00:00"))
            except ValueError:
                posted_at = None

        return CanonicalJobDraft(
            provider_name=self.name,
            external_id=raw.external_id,
            dedup_fingerprint=compute_dedup_fingerprint(company, title, "remote"),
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
            work_mode="remote",
            employment_type=str(p.get("job_type", "full_time") or "full_time").lower(),
            description_text=description,
            is_agency=detect_agency(company, description),
            posted_at=posted_at,
        )


class ArbeitnowProvider(BaseJobProvider):
    """Arbeitnow public job board API connector."""

    name = "arbeitnow"
    display_name = "Arbeitnow"
    coverage = "Global Remote + Europe"
    domains = "Tech, Business, Ops"
    requires_api_key = False

    def is_configured(self, settings: Settings) -> bool:
        """Arbeitnow requires no API key."""
        return True

    async def fetch_jobs(
        self,
        query: ProviderQuery,
        client: httpx.AsyncClient,
        settings: Settings,
    ) -> list[RawJobPayload]:
        """Fetch postings from Arbeitnow JSON API."""
        response = await client.get(
            "https://www.arbeitnow.com/api/job-board-api",
            params={"page": query.page},
            headers={"User-Agent": DEFAULT_USER_AGENT},
        )
        if response.status_code >= 400:
            raise ProviderFetchError(
                f"Arbeitnow HTTP {response.status_code}",
                status_code=response.status_code,
            )
        kw = query.keywords.strip().lower()
        items = response.json().get("data") or []
        payloads: list[RawJobPayload] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            if kw and kw not in f"{item.get('title', '')} {item.get('description', '')}".lower():
                continue
            payloads.append(
                RawJobPayload(
                    provider_name=self.name,
                    external_id=str(item.get("slug", "")),
                    source_url=str(item.get("url", "")),
                    payload=dict(item),
                )
            )
        return payloads

    def normalize(self, raw: RawJobPayload) -> CanonicalJobDraft:
        """Normalize Arbeitnow posting."""
        p = raw.payload
        title = str(p.get("title", "")).strip()
        company = str(p.get("company_name", "")).strip() or "Unknown Employer"
        location = str(p.get("location", "")).strip()
        description = strip_html(str(p.get("description", "")))
        is_remote = bool(p.get("remote"))
        work_mode = "remote" if is_remote else detect_work_mode(location, title, description)
        country, state, city = extract_location_parts(location)
        loc_key = "remote" if work_mode == "remote" else (city or location or "global")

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
            location=location or ("Remote" if is_remote else ""),
            country=country,
            state_region=state,
            city=city,
            work_mode=work_mode,
            description_text=description,
            is_agency=detect_agency(company, description),
        )


class RemoteOkProvider(BaseJobProvider):
    """RemoteOK public JSON feed connector."""

    name = "remoteok"
    display_name = "RemoteOK"
    coverage = "Global Remote"
    domains = "Tech, Product, Support, Ops"
    requires_api_key = False

    def is_configured(self, settings: Settings) -> bool:
        """RemoteOK requires no API key."""
        return True

    async def fetch_jobs(
        self,
        query: ProviderQuery,
        client: httpx.AsyncClient,
        settings: Settings,
    ) -> list[RawJobPayload]:
        """Fetch global remote jobs from RemoteOK JSON feed."""
        response = await client.get(
            "https://remoteok.com/api",
            headers={"User-Agent": DEFAULT_USER_AGENT},
        )
        if response.status_code >= 400:
            raise ProviderFetchError(
                f"RemoteOK HTTP {response.status_code}",
                status_code=response.status_code,
            )
        rows = response.json()
        if not isinstance(rows, list):
            return []
        kw = query.keywords.strip().lower()
        payloads: list[RawJobPayload] = []
        for item in rows:
            # RemoteOK element 0 is a legal/metadata header lacking position/id.
            if not isinstance(item, dict) or not item.get("position"):
                continue
            title = str(item.get("position", ""))
            desc = str(item.get("description", ""))
            if kw and kw not in f"{title} {desc}".lower():
                continue
            payloads.append(
                RawJobPayload(
                    provider_name=self.name,
                    external_id=str(item.get("id", "")),
                    source_url=str(item.get("url", "")),
                    payload=dict(item),
                )
            )
            if len(payloads) >= query.results_per_page:
                break
        return payloads

    def normalize(self, raw: RawJobPayload) -> CanonicalJobDraft:
        """Normalize RemoteOK posting."""
        p = raw.payload
        title = str(p.get("position", "")).strip()
        company = str(p.get("company", "")).strip() or "Unknown Employer"
        location = str(p.get("location", "Remote")).strip()
        description = strip_html(str(p.get("description", "")))
        country, state, city = extract_location_parts(location, default_country="GLOBAL")

        sal_min = float(p["salary_min"]) if p.get("salary_min") else None
        sal_max = float(p["salary_max"]) if p.get("salary_max") else None
        currency = "USD" if (sal_min or sal_max) else None

        posted_at: datetime | None = None
        epoch = p.get("epoch")
        if isinstance(epoch, int | float):
            posted_at = datetime.fromtimestamp(float(epoch), tz=UTC)

        return CanonicalJobDraft(
            provider_name=self.name,
            external_id=raw.external_id,
            dedup_fingerprint=compute_dedup_fingerprint(company, title, "remote"),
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
            work_mode="remote",
            salary_min=sal_min,
            salary_max=sal_max,
            salary_currency=currency,
            description_text=description,
            is_agency=detect_agency(company, description),
            posted_at=posted_at,
        )
