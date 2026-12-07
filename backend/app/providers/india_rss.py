"""Configurable public India RSS/Atom feed provider for academia, PSU, and regional jobs.

Purpose: Parses public RSS 2.0 and Atom feeds (universities, academic portals, PSU/NCS feeds)
configured in config.yaml or query.rss_urls using stdlib xml.etree.ElementTree.
Inputs: Feed URLs from Settings or ProviderQuery.
Outputs: RawJobPayload items normalized into CanonicalJobDraft.
Architecture role: Extensible zero-key India non-tech & academic discovery provider.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime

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


def _child_text(element: ET.Element, *tag_names: str) -> str:
    """Read first matching child element text ignoring XML namespaces."""
    for child in element:
        local = child.tag.split("}")[-1].lower()
        if local in tag_names and child.text:
            return child.text.strip()
    return ""


def _atom_link(entry: ET.Element) -> str:
    """Extract href or text link from Atom entry or RSS item."""
    for child in entry:
        local = child.tag.split("}")[-1].lower()
        if local == "link":
            href = child.attrib.get("href")
            if href:
                return href.strip()
            if child.text:
                return child.text.strip()
    return ""


class IndiaRssProvider(BaseJobProvider):
    """RSS/Atom job feed connector for Indian universities, PSUs, and open portals."""

    name = "india_rss"
    display_name = "India Public RSS Feeds"
    coverage = "India"
    domains = "Academia, Teaching, PSU, Regional"
    requires_api_key = False
    monthly_quota = None

    def is_configured(self, settings: Settings) -> bool:
        """Return True when at least one RSS feed URL is configured."""
        return len(settings.yaml.providers.india_rss_feeds) > 0

    async def fetch_jobs(
        self,
        query: ProviderQuery,
        client: httpx.AsyncClient,
        settings: Settings,
    ) -> list[RawJobPayload]:
        """Fetch and parse configured RSS/Atom XML feeds."""
        feed_urls = query.rss_urls or settings.yaml.providers.india_rss_feeds
        if not feed_urls:
            return []

        payloads: list[RawJobPayload] = []
        kw = query.keywords.strip().lower()
        for feed_url in feed_urls:
            response = await client.get(
                feed_url,
                headers={"User-Agent": DEFAULT_USER_AGENT},
            )
            if response.status_code >= 400:
                raise ProviderFetchError(
                    f"RSS feed {feed_url} HTTP {response.status_code}",
                    status_code=response.status_code,
                )
            try:
                root = ET.fromstring(response.text)
            except ET.ParseError as exc:
                raise ProviderFetchError(f"Invalid RSS XML from {feed_url}: {exc}") from exc

            entries = [
                elem for elem in root.iter() if elem.tag.split("}")[-1].lower() in {"item", "entry"}
            ]
            for entry in entries:
                title = _child_text(entry, "title")
                summary = _child_text(entry, "description", "summary", "content")
                if kw and kw not in f"{title} {summary}".lower():
                    continue
                link = _atom_link(entry)
                guid = _child_text(entry, "guid", "id") or link or title
                company = _child_text(entry, "author", "creator", "source") or "Public Portal"
                location = _child_text(entry, "location") or "India"
                pub_date = _child_text(entry, "pubdate", "published", "updated")
                payloads.append(
                    RawJobPayload(
                        provider_name=self.name,
                        external_id=guid,
                        source_url=link or feed_url,
                        payload={
                            "title": title,
                            "description": summary,
                            "company": company,
                            "location": location,
                            "pub_date": pub_date,
                        },
                    )
                )
        return payloads

    def normalize(self, raw: RawJobPayload) -> CanonicalJobDraft:
        """Normalize an RSS/Atom job entry into CanonicalJobDraft."""
        p = raw.payload
        title = str(p.get("title", "")).strip()
        company = str(p.get("company", "")).strip() or "Public Portal"
        location = str(p.get("location", "India")).strip()
        description = strip_html(str(p.get("description", "")))
        country, state, city = extract_location_parts(location, default_country="in")
        work_mode = detect_work_mode(location, title, description)
        loc_key = "remote" if work_mode == "remote" else (city or location or "in")

        posted_at: datetime | None = None
        pub_raw = str(p.get("pub_date", ""))
        if pub_raw:
            try:
                posted_at = parsedate_to_datetime(pub_raw)
            except (ValueError, TypeError):
                try:
                    posted_at = datetime.fromisoformat(pub_raw.replace("Z", "+00:00"))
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
            description_text=description,
            is_agency=detect_agency(company, description),
            posted_at=posted_at,
        )
