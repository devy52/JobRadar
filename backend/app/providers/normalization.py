"""Deterministic job normalization, URL canonicalization, and deduplication helpers.

Purpose: Normalizes heterogeneous job payloads across India all-domain and global remote
providers into clean, comparable fields and SHA-256 deduplication fingerprints.
Inputs: Raw job title, company, URL, location, and HTML/plain description text.
Outputs: Clean plain text, canonical URLs, domain category, location parts, work mode, agency flag.
Architecture role: Shared normalization layer used by every BaseJobProvider implementation.
"""

from __future__ import annotations

import hashlib
import html
import re
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

TRACKING_QUERY_PARAMS = frozenset({
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "ref",
    "src",
    "gh_src",
    "lever-source",
    "trk",
    "fbclid",
    "gclid",
})

INDIA_CITY_ALIASES: dict[str, tuple[str, str]] = {
    "bengaluru": ("Karnataka", "Bengaluru"),
    "bangalore": ("Karnataka", "Bengaluru"),
    "mumbai": ("Maharashtra", "Mumbai"),
    "pune": ("Maharashtra", "Pune"),
    "navi mumbai": ("Maharashtra", "Navi Mumbai"),
    "thane": ("Maharashtra", "Thane"),
    "new delhi": ("Delhi", "New Delhi"),
    "delhi ncr": ("Delhi NCR", "Delhi NCR"),
    "delhi": ("Delhi", "Delhi"),
    "gurugram": ("Haryana", "Gurugram"),
    "gurgaon": ("Haryana", "Gurugram"),
    "noida": ("Uttar Pradesh", "Noida"),
    "hyderabad": ("Telangana", "Hyderabad"),
    "chennai": ("Tamil Nadu", "Chennai"),
    "kolkata": ("West Bengal", "Kolkata"),
    "ahmedabad": ("Gujarat", "Ahmedabad"),
    "jaipur": ("Rajasthan", "Jaipur"),
    "chandigarh": ("Chandigarh", "Chandigarh"),
    "kochi": ("Kerala", "Kochi"),
    "indore": ("Madhya Pradesh", "Indore"),
    "lucknow": ("Uttar Pradesh", "Lucknow"),
}

DOMAIN_KEYWORDS: dict[str, tuple[str, ...]] = {
    "education_academia": (
        "professor",
        "lecturer",
        "teacher",
        "faculty",
        "ugc net",
        "csir net",
        "b.ed",
        "m.ed",
        "cbse",
        "icse",
        "curriculum",
        "pedagogy",
        "principal",
        "dean",
        "phd",
        "academic",
    ),
    "human_resources": (
        "hrbp",
        "human resources",
        "hr manager",
        "hr executive",
        "talent acquisition",
        "recruiter",
        "payroll",
        "statutory compliance",
        "posh",
        "employee relations",
        "shrm",
        "people operations",
    ),
    "finance_ops": (
        "chartered accountant",
        "accountant",
        "finance",
        "auditor",
        "taxation",
        "gst",
        "tds",
        "tally",
        "sap fico",
        "supply chain",
        "procurement",
        "operations manager",
        "logistics",
    ),
    "healthcare": (
        "doctor",
        "physician",
        "mbbs",
        "nurse",
        "pharmacist",
        "clinical research",
        "pharmacovigilance",
        "hospital",
        "medical",
    ),
    "tech": (
        "software",
        "engineer",
        "developer",
        "python",
        "java",
        "react",
        "typescript",
        "backend",
        "frontend",
        "full-stack",
        "fullstack",
        "devops",
        "data analyst",
        "data scientist",
        "kubernetes",
    ),
}

AGENCY_KEYWORDS = (
    "staffing",
    "recruitment",
    "recruiting",
    "talent partners",
    "manpower",
    "placement consultancy",
    "hr consultancy",
    "headhunters",
    "executive search",
    "on behalf of our client",
)


class _TextExtractorParser(HTMLParser):
    """Lightweight stdlib HTML-to-text extractor."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []

    def handle_data(self, data: str) -> None:
        """Collect visible text segments."""
        if data:
            self._parts.append(data)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Insert spacing around block HTML tags."""
        tag_lower = tag.lower()
        if tag_lower in {"p", "br", "li", "div", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}:
            self._parts.append("\n")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Insert newline for self-closing tags such as <br/>."""
        if tag.lower() in {"br", "hr"}:
            self._parts.append("\n")

    def get_text(self) -> str:
        """Return unescaped whitespace-normalized plain text."""
        raw = html.unescape("".join(self._parts))
        cleaned = re.sub(r"<[^>]+>", " ", raw)
        lines = [re.sub(r"[ \t]+", " ", line).strip() for line in cleaned.splitlines()]
        collapsed = "\n".join(line for line in lines if line)
        return re.sub(r"\n{3,}", "\n\n", collapsed).strip()


def strip_html(text: str) -> str:
    """Convert raw or HTML-escaped markup into clean plain text."""
    if not text:
        return ""
    unescaped = text
    # RemoteOK/Remotive feeds often double-encode HTML entities (&lt;p&gt;).
    for _ in range(3):
        next_pass = html.unescape(unescaped)
        if next_pass == unescaped:
            break
        unescaped = next_pass
    parser = _TextExtractorParser()
    parser.feed(unescaped)
    parser.close()
    return parser.get_text()


def canonicalize_url(url: str) -> str:
    """Strip tracking query parameters and fragments from a job posting URL."""
    raw = url.strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    clean_query = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in TRACKING_QUERY_PARAMS and not k.lower().startswith("utm_")
    ]
    return urlunparse(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path.rstrip("/") or "/",
            parsed.params,
            urlencode(clean_query),
            "",
        )
    )


def normalize_title(title: str) -> str:
    """Normalize a job title for deterministic comparison and deduplication."""
    lowered = title.lower()
    cleaned = re.sub(r"[^a-z0-9]+", " ", lowered)
    return re.sub(r"\s+", " ", cleaned).strip()


def normalize_company(company: str) -> str:
    """Normalize company or institution name by stripping common legal suffixes."""
    lowered = re.sub(r"[^a-z0-9]+", " ", company.lower()).strip()
    suffixes = (
        " pvt ltd",
        " private limited",
        " limited",
        " ltd",
        " inc",
        " llc",
        " corp",
        " india",
    )
    for suffix in suffixes:
        if lowered.endswith(suffix):
            lowered = lowered[: -len(suffix)].strip()
    return lowered


def compute_dedup_fingerprint(company: str, title: str, location_key: str) -> str:
    """Compute deterministic SHA-256 fingerprint for cross-source deduplication."""
    norm_c = normalize_company(company)
    norm_t = normalize_title(title)
    norm_l = re.sub(r"[^a-z0-9]+", " ", location_key.lower()).strip() or "unspecified"
    payload = f"{norm_c}|{norm_t}|{norm_l}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def classify_domain_category(title: str, description: str) -> str:
    """Classify a posting into JobRadar's multi-domain categories."""
    combined = f"{title} {description[:1500]}".lower()
    scores: dict[str, int] = {}
    for category, terms in DOMAIN_KEYWORDS.items():
        score = sum(1 for term in terms if term in combined)
        if score > 0:
            scores[category] = score
    if not scores:
        return "general"
    return max(scores, key=lambda key: scores[key])


def detect_work_mode(location: str, title: str, description: str) -> str:
    """Detect remote, hybrid, or onsite work mode deterministically."""
    head = f"{location} {title}".lower()
    body = description[:800].lower()
    if "hybrid" in head or "hybrid" in body:
        return "hybrid"
    if "remote" in head or "work from home" in head or "anywhere" in head:
        return "remote"
    if "onsite" in head or "on-site" in head or "in-office" in head:
        return "onsite"
    if "remote" in body or "work from home" in body:
        return "remote"
    return "unspecified"


def extract_location_parts(location: str, default_country: str = "") -> tuple[str, str, str]:
    """Extract (country, state_region, city) recognizing Indian cities and remote labels."""
    loc = location.strip()
    lowered = loc.lower()
    for alias, (state, city) in INDIA_CITY_ALIASES.items():
        if alias in lowered:
            return ("IN", state, city)
    if "india" in lowered or default_country.lower() == "in":
        return ("IN", "", loc)
    if "remote" in lowered or "worldwide" in lowered or "anywhere" in lowered:
        return ("GLOBAL", "", "Remote")
    if default_country:
        return (default_country.upper(), "", loc)
    return ("", "", loc)


def detect_agency(company: str, description: str) -> bool:
    """Heuristically identify staffing agencies or third-party recruiting consultancies."""
    combined = f"{company} {description[:600]}".lower()
    return any(term in combined for term in AGENCY_KEYWORDS)
