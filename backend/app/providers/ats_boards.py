"""Direct company ATS public JSON board providers (Greenhouse, Lever, Ashby).

Purpose: Fetches clean direct-employer postings for configured company board tokens.
Inputs: Company board tokens from config.yaml providers.ats_boards and ProviderQuery.
Outputs: RawJobPayload items normalized into CanonicalJobDraft.
Architecture role: Zero-key direct ATS connectors documented in docs/PROVIDERS.md.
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
    detect_work_mode,
    extract_location_parts,
    normalize_title,
    strip_html,
)


class GreenhouseProvider(BaseJobProvider):
    """Greenhouse public Job Board API connector."""

    name = "greenhouse"
    display_name = "Greenhouse ATS"
    coverage = "Global + India Offices"
    domains = "Tech, Product, People/HR, Ops"
    requires_api_key = False

    def is_configured(self, settings: Settings) -> bool:
        """Return True when at least one Greenhouse board token is configured."""
        return len(settings.yaml.providers.ats_boards.get("greenhouse", [])) > 0

    async def fetch_jobs(
        self,
        query: ProviderQuery,
        client: httpx.AsyncClient,
        settings: Settings,
    ) -> list[RawJobPayload]:
        """Fetch open jobs for each configured Greenhouse board token."""
        tokens = settings.yaml.providers.ats_boards.get("greenhouse", [])
        if not tokens:
            return []
        kw = query.keywords.strip().lower()
        payloads: list[RawJobPayload] = []
        for token in tokens:
            url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs"
            response = await client.get(
                url,
                params={"content": "true"},
                headers={"User-Agent": DEFAULT_USER_AGENT},
            )
            if response.status_code >= 400:
                raise ProviderFetchError(
                    f"Greenhouse {token} HTTP {response.status_code}",
                    status_code=response.status_code,
                )
            for item in response.json().get("jobs") or []:
                if not isinstance(item, dict):
                    continue
                title = str(item.get("title", ""))
                content = str(item.get("content", ""))
                if kw and kw not in f"{title} {content}".lower():
                    continue
                copy = dict(item)
                copy["_company"] = token
                payloads.append(
                    RawJobPayload(
                        provider_name=self.name,
                        external_id=str(item.get("id", "")),
                        source_url=str(item.get("absolute_url", "")),
                        payload=copy,
                    )
                )
        return payloads

    def normalize(self, raw: RawJobPayload) -> CanonicalJobDraft:
        """Normalize a Greenhouse job posting."""
        p = raw.payload
        title = str(p.get("title", "")).strip()
        company = str(p.get("_company", "Employer")).strip()
        loc_obj = p.get("location")
        location = (
            str(loc_obj.get("name", "")).strip() if isinstance(loc_obj, dict) else ""
        )
        description = strip_html(str(p.get("content", "")))
        country, state, city = extract_location_parts(location)
        work_mode = detect_work_mode(location, title, description)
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
            location=location,
            country=country,
            state_region=state,
            city=city,
            work_mode=work_mode,
            description_text=description,
            is_agency=False,
        )


class LeverProvider(BaseJobProvider):
    """Lever public Postings API connector."""

    name = "lever"
    display_name = "Lever ATS"
    coverage = "Global + India Offices"
    domains = "Tech, Product, People/HR, Ops"
    requires_api_key = False

    def is_configured(self, settings: Settings) -> bool:
        """Return True when at least one Lever company slug is configured."""
        return len(settings.yaml.providers.ats_boards.get("lever", [])) > 0

    async def fetch_jobs(
        self,
        query: ProviderQuery,
        client: httpx.AsyncClient,
        settings: Settings,
    ) -> list[RawJobPayload]:
        """Fetch open postings for each configured Lever company slug."""
        companies = settings.yaml.providers.ats_boards.get("lever", [])
        if not companies:
            return []
        kw = query.keywords.strip().lower()
        payloads: list[RawJobPayload] = []
        for company in companies:
            url = f"https://api.lever.co/v0/postings/{company}"
            response = await client.get(
                url,
                params={"mode": "json"},
                headers={"User-Agent": DEFAULT_USER_AGENT},
            )
            if response.status_code >= 400:
                raise ProviderFetchError(
                    f"Lever {company} HTTP {response.status_code}",
                    status_code=response.status_code,
                )
            rows = response.json()
            if not isinstance(rows, list):
                continue
            for item in rows:
                if not isinstance(item, dict):
                    continue
                title = str(item.get("text", ""))
                desc = str(item.get("descriptionPlain", "") or item.get("description", ""))
                if kw and kw not in f"{title} {desc}".lower():
                    continue
                copy = dict(item)
                copy["_company"] = company
                payloads.append(
                    RawJobPayload(
                        provider_name=self.name,
                        external_id=str(item.get("id", "")),
                        source_url=str(item.get("hostedUrl", "")),
                        payload=copy,
                    )
                )
        return payloads

    def normalize(self, raw: RawJobPayload) -> CanonicalJobDraft:
        """Normalize a Lever posting."""
        p = raw.payload
        title = str(p.get("text", "")).strip()
        company = str(p.get("_company", "Employer")).strip()
        cats = p.get("categories")
        location = (
            str(cats.get("location", "")).strip() if isinstance(cats, dict) else ""
        )
        description = strip_html(str(p.get("descriptionPlain", "") or p.get("description", "")))
        country, state, city = extract_location_parts(location)
        work_mode = str(p.get("workplaceType", "")).lower()
        if work_mode not in {"remote", "hybrid", "onsite"}:
            work_mode = detect_work_mode(location, title, description)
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
            location=location,
            country=country,
            state_region=state,
            city=city,
            work_mode=work_mode,
            description_text=description,
            is_agency=False,
        )


class AshbyProvider(BaseJobProvider):
    """Ashby public job board API connector."""

    name = "ashby"
    display_name = "Ashby ATS"
    coverage = "Global + India Offices"
    domains = "Tech, Product, People/HR, GTM"
    requires_api_key = False

    def is_configured(self, settings: Settings) -> bool:
        """Return True when at least one Ashby board slug is configured."""
        return len(settings.yaml.providers.ats_boards.get("ashby", [])) > 0

    async def fetch_jobs(
        self,
        query: ProviderQuery,
        client: httpx.AsyncClient,
        settings: Settings,
    ) -> list[RawJobPayload]:
        """Fetch postings for each configured Ashby board."""
        boards = settings.yaml.providers.ats_boards.get("ashby", [])
        if not boards:
            return []
        kw = query.keywords.strip().lower()
        payloads: list[RawJobPayload] = []
        for board in boards:
            url = f"https://api.ashbyhq.com/posting-api/job-board/{board}"
            response = await client.get(url, headers={"User-Agent": DEFAULT_USER_AGENT})
            if response.status_code >= 400:
                raise ProviderFetchError(
                    f"Ashby {board} HTTP {response.status_code}",
                    status_code=response.status_code,
                )
            for item in response.json().get("jobs") or []:
                if not isinstance(item, dict):
                    continue
                title = str(item.get("title", ""))
                desc = str(item.get("descriptionPlain", "") or item.get("descriptionHtml", ""))
                if kw and kw not in f"{title} {desc}".lower():
                    continue
                copy = dict(item)
                copy["_company"] = board
                payloads.append(
                    RawJobPayload(
                        provider_name=self.name,
                        external_id=str(item.get("id", "")),
                        source_url=str(item.get("jobUrl", "")),
                        payload=copy,
                    )
                )
        return payloads

    def normalize(self, raw: RawJobPayload) -> CanonicalJobDraft:
        """Normalize an Ashby posting."""
        p = raw.payload
        title = str(p.get("title", "")).strip()
        company = str(p.get("_company", "Employer")).strip()
        location = str(p.get("location", "")).strip()
        description = strip_html(
            str(p.get("descriptionPlain", "") or p.get("descriptionHtml", ""))
        )
        country, state, city = extract_location_parts(location)
        is_remote = bool(p.get("isRemote"))
        work_mode = "remote" if is_remote else detect_work_mode(location, title, description)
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
            location=location,
            country=country,
            state_region=state,
            city=city,
            work_mode=work_mode,
            description_text=description,
            is_agency=False,
        )
