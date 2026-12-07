"""Lightweight deterministic PDF/DOCX resume parser and multi-domain profile extractor.

Purpose: Extracts clean text from PDF, DOCX, TXT, and MD resumes without heavy Docling
dependencies, and builds a domain-agnostic CandidateProfileData covering India all-domain
professions (academia/teaching, HR, finance, healthcare, operations, tech) and global remote.
Inputs: Raw uploaded file bytes + filename, or extracted resume text.
Outputs: Normalized plain text and structured CandidateProfileData.
Architecture role: Gate 1 resume ingestion and profile initialization service.
"""

from __future__ import annotations

import io
import re
from datetime import UTC, datetime

import docx
import pymupdf

from app.schemas.common import (
    CandidateProfileData,
    CertificationEntry,
    EducationEntry,
    ProfileLink,
)

ALLOWED_EXTENSIONS = frozenset({".pdf", ".docx", ".txt", ".md"})
EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_CANDIDATE_PATTERN = re.compile(
    r"(?<!\d)(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{2,5}\)?[\s.-]*){2,5}\d{2,5}(?!\d)"
)
INDIAN_MOBILE_PATTERN = re.compile(r"(?<!\d)(?:\+91[\s.-]?|0)?[6-9]\d{9}(?!\d)")
DATE_LIKE_PATTERN = re.compile(
    r"^\s*(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}[/-]\d{1,2}[/-]\d{1,2})\s*$"
)
YEAR_SPAN_COMPACT_PATTERN = re.compile(
    r"^\s*(?:19|20)\d{2}\s*[-–—]\s*(?:19|20)\d{2}\s*$"
)
GITHUB_USER_PATTERN = re.compile(
    r"\bgithub(?:\s+handle|\s+username|\s+id)?\s*(?:[:|\-–—/]\s*@?|\s+@)"
    r"([A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?)\b",
    re.IGNORECASE,
)
LINKEDIN_USER_PATTERN = re.compile(
    r"\blinkedin(?:\s+handle|\s+username|\s+id)?\s*(?:[:|\-–—/]\s*@?|\s+@)(?:in/)?"
    r"([A-Za-z0-9][A-Za-z0-9._-]{1,60})\b",
    re.IGNORECASE,
)
USERNAME_STOP_WORDS = frozenset({
    "com",
    "in",
    "io",
    "org",
    "net",
    "http",
    "https",
    "www",
    "profile",
    "link",
    "url",
    "account",
    "repositories",
    "repos",
})
MONTH_MAP: dict[str, int] = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "sept": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}
HTTP_URL_PATTERN = re.compile(r"https?://[^\s<>\"')\]]+", re.IGNORECASE)
BARE_PROFILE_URL_PATTERN = re.compile(
    r"\b(?:www\.)?(?:linkedin\.com/in/[A-Za-z0-9._-]+/?|github\.com/[A-Za-z0-9._-]+/?|"
    r"orcid\.org/[0-9-]+/?|scholar\.google\.[A-Za-z.]+/citations[^\s<>\"')\]]*|"
    r"behance\.net/[A-Za-z0-9._-]+/?|dribbble\.com/[A-Za-z0-9._-]+/?|"
    r"medium\.com/@?[A-Za-z0-9._-]+/?)",
    re.IGNORECASE,
)
MONTH_NAME_PATTERN = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
)
EDU_DATE_RANGE_PATTERN = re.compile(
    rf"\b((?:{MONTH_NAME_PATTERN}[\s.,-]+)?(?:19|20)\d{{2}})\s*(?:[-–—]+|\bto\b)\s*"
    rf"((?:{MONTH_NAME_PATTERN}[\s.,-]+)?(?:19|20)\d{{2}}|present|current|expected)\b",
    re.IGNORECASE,
)
STANDALONE_CERT_DATE_PATTERN = re.compile(
    rf"^\s*(?:issued\s+)?(?:{MONTH_NAME_PATTERN}[\s.,/-]+)?(?:19|20)\d{{2}}"
    rf"(?:\s*[-–—to]+\s*(?:{MONTH_NAME_PATTERN}[\s.,/-]+)?(?:(?:19|20)\d{{2}}|present|current))?\s*$",
    re.IGNORECASE,
)
PROFILE_ONLY_LABELS = frozenset({
    "LinkedIn",
    "GitHub",
    "Portfolio",
    "Google Scholar",
    "ORCID",
    "Behance",
    "Dribbble",
    "Medium",
})
INSTITUTION_KEYWORDS_PATTERN = re.compile(
    r"\b(?:university|college|institute|school|academy|iit|nit|iiit|bits|polytechnic|vidyalaya)\b",
    re.IGNORECASE,
)
GRADE_PATTERN = re.compile(
    r"(?:CGPA|GPA|Percentage|Score|Marks)\s*[:\-]?\s*"
    r"(\d+(?:\.\d+)?(?:\s*/\s*\d+(?:\.\d+)?)?\s*%?)|"
    r"\b(\d{2}(?:\.\d+)?%|\d\.\d{1,2}\s*/\s*(?:10|4)(?:\.0)?)\b",
    re.IGNORECASE,
)
YEAR_SPAN_IN_LINE = re.compile(
    r"\b((?:19|20)\d{2})\s*[-–—to]+\s*((?:19|20)\d{2}|present|current|expected)\b",
    re.IGNORECASE,
)
SINGLE_YEAR_IN_LINE = re.compile(
    rf"\b((?:{MONTH_NAME_PATTERN}[\s.,-]+)?(?:19|20)\d{{2}})\b",
    re.IGNORECASE,
)
EXPLICIT_YEARS_PATTERN = re.compile(
    r"\b(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?experience\b",
    re.IGNORECASE,
)
MONTH_OR_YEAR_RANGE_PATTERN = re.compile(
    r"\b(?:(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*[\s.,-]+)?"
    r"((?:19|20)\d{2})\s*[-–—to]+\s*"
    r"(?:(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*[\s.,-]+)?"
    r"((?:19|20)\d{2}|present|current|till\s+date)\b",
    re.IGNORECASE,
)
MD_DEGREE_PATTERN = re.compile(
    r"(?<![A-Za-z0-9])M\.?D\.?(?![A-Za-z0-9])(?!\s+(?:University|College|Institute|Board|School)\b)"
)
SENIOR_TITLE_PATTERN = re.compile(
    r"\b(?:senior|sr\.?)\s+(?!school\b|secondary\b|high\b|students?\b|classes?\b|citizen)[a-z]+",
    re.IGNORECASE,
)

SECTION_ALIASES: dict[str, tuple[str, ...]] = {
    "summary": (
        "summary",
        "profile",
        "objective",
        "about me",
        "career objective",
        "professional summary",
        "profile summary",
    ),
    "experience": (
        "experience",
        "work experience",
        "professional experience",
        "employment",
        "employment history",
        "teaching experience",
        "academic experience",
        "career history",
        "internships",
        "internship experience",
    ),
    "education": (
        "education",
        "academic qualifications",
        "educational qualifications",
        "academic background",
        "qualifications",
    ),
    "skills": (
        "skills",
        "core competencies",
        "technical skills",
        "skills & tools",
        "tools & technologies",
        "technologies",
        "programming languages",
        "competencies",
        "key strengths",
        "strengths",
        "key skills",
    ),
    "certifications": (
        "certifications",
        "certificates",
        "licenses",
        "licenses & certifications",
        "certifications & licenses",
        "courses & certifications",
        "training & certifications",
        "credentials",
        "awards",
    ),
    "publications": ("publications", "research", "papers", "journals"),
    "projects": ("projects", "key projects"),
    "languages": ("languages", "languages known"),
}

DOMAIN_SKILLS: dict[str, tuple[str, ...]] = {
    "education_academia": (
        "PhD",
        "M.Phil",
        "UGC NET",
        "CSIR NET",
        "SET",
        "SLET",
        "B.Ed",
        "M.Ed",
        "CTET",
        "CBSE",
        "ICSE",
        "Curriculum Design",
        "Pedagogy",
        "Scopus",
        "NAAC",
        "NBA",
        "Assistant Professor",
        "Associate Professor",
        "Lecturer",
        "PGT",
        "TGT",
        "PRT",
        "Hindi Teacher",
        "Teacher",
        "Classroom Management",
        "Research Supervision",
    ),
    "human_resources": (
        "HRBP",
        "SHRM",
        "CIPD",
        "Talent Acquisition",
        "Payroll",
        "Statutory Compliance",
        "PF",
        "ESIC",
        "POSH",
        "Workday",
        "SAP SuccessFactors",
        "Keka",
        "Darwinbox",
        "Employee Relations",
        "Performance Management",
        "Onboarding",
        "HR Manager",
        "Recruiter",
    ),
    "finance_ops": (
        "CA",
        "CPA",
        "CFA",
        "CMA",
        "GST",
        "TDS",
        "Tally",
        "SAP FICO",
        "Financial Modeling",
        "Auditing",
        "Supply Chain",
        "Procurement",
        "Logistics",
        "Six Sigma",
        "Accountant",
        "Operations Manager",
    ),
    "healthcare": (
        "MBBS",
        "MD",
        "B.Pharm",
        "M.Pharm",
        "Clinical Research",
        "Pharmacovigilance",
        "NABH",
        "Patient Care",
    ),
    "tech": (
        "Python",
        "FastAPI",
        "Django",
        "Flask",
        "React",
        "Next.js",
        "Vue",
        "Angular",
        "TypeScript",
        "JavaScript",
        "HTML",
        "CSS",
        "Tailwind CSS",
        "C++",
        "C#",
        "Go",
        "Rust",
        "PostgreSQL",
        "MySQL",
        "MongoDB",
        "Redis",
        "SQL",
        "GraphQL",
        "Docker",
        "Kubernetes",
        "Linux",
        "AWS",
        "Azure",
        "GCP",
        "Java",
        "Spring Boot",
        "Node.js",
        "Git",
        "REST API",
        "PyTorch",
        "TensorFlow",
        "Scikit-learn",
        "Pandas",
        "NumPy",
        "LangChain",
        "Machine Learning",
        "Deep Learning",
        "Tableau",
        "Excel",
        "Figma",
        "Flutter",
        "Kotlin",
        "Swift",
        "AutoCAD",
        "MATLAB",
        "Agile",
        "Scrum",
        "Project Management",
        "Software Engineer",
        "Full-Stack Engineer",
        "Backend Engineer",
        "Data Analyst",
        "Power BI",
    ),
}

CREDENTIALS_SET = frozenset({
    "PhD",
    "M.Phil",
    "UGC NET",
    "CSIR NET",
    "SET",
    "SLET",
    "B.Ed",
    "M.Ed",
    "CTET",
    "GATE",
    "SHRM",
    "CIPD",
    "POSH",
    "CA",
    "CPA",
    "CFA",
    "CMA",
    "PMP",
    "CKA",
    "CCNA",
    "CompTIA",
    "NISM",
    "AWS Certified",
    "Six Sigma",
    "MBBS",
    "MD",
    "B.Pharm",
    "M.Pharm",
})

ROLE_TITLES = (
    "AI/ML Engineer",
    "Generative AI Engineer",
    "Machine Learning Engineer",
    "AI Engineer",
    "Computer Vision Engineer",
    "NLP Engineer",
    "LLM Engineer",
    "MLOps Engineer",
    "Data Scientist",
    "Data Engineer",
    "Data Analyst",
    "Business Analyst",
    "Assistant Professor",
    "Associate Professor",
    "Professor",
    "Lecturer",
    "PGT Hindi Teacher",
    "TGT Hindi Teacher",
    "Hindi Teacher",
    "PGT Teacher",
    "TGT Teacher",
    "PGT",
    "TGT",
    "Teacher",
    "Principal",
    "HR Manager",
    "HRBP",
    "Talent Acquisition Specialist",
    "Recruiter",
    "Chartered Accountant",
    "Accountant",
    "Financial Analyst",
    "Operations Manager",
    "Full-Stack Engineer",
    "Backend Engineer",
    "Frontend Engineer",
    "Software Engineer",
    "Python Developer",
    "DevOps Engineer",
    "QA Engineer",
    "Product Manager",
    "UI/UX Designer",
    "Clinical Research Associate",
    "ML Engineer",
)

LLM_LAW_DEGREE_PATTERN = re.compile(
    r"(?<![A-Za-z0-9])LL\.M\.?(?![A-Za-z0-9])",
    re.IGNORECASE,
)

EDUCATION_PATTERNS = (
    "PhD",
    "Ph.D",
    "M.Phil",
    "M.Tech",
    "B.Tech",
    "B.E",
    "M.Sc",
    "B.Sc",
    "MBA",
    "BBA",
    "MCA",
    "BCA",
    "M.Com",
    "B.Com",
    "LLB",
    "LLM",
    "M.A",
    "B.A",
    "B.Ed",
    "M.Ed",
    "Diploma",
    "MBBS",
    "MD",
    "B.Pharm",
    "M.Pharm",
)

KNOWN_LOCATIONS = (
    "Bengaluru",
    "Bangalore",
    "Mumbai",
    "Delhi",
    "New Delhi",
    "Delhi NCR",
    "NCR",
    "Gurugram",
    "Gurgaon",
    "Noida",
    "Hyderabad",
    "Pune",
    "Chennai",
    "Kolkata",
    "Ahmedabad",
    "Jaipur",
    "Chandigarh",
    "Kochi",
    "Indore",
    "Lucknow",
    "India",
)

WORK_MODE_TERMS = ("Remote", "Hybrid", "Onsite", "On-site")
KNOWN_LANGUAGES = (
    "Hindi",
    "English",
    "Telugu",
    "Tamil",
    "Kannada",
    "Malayalam",
    "Marathi",
    "Bengali",
    "Gujarati",
    "Punjabi",
    "Urdu",
    "Sanskrit",
    "French",
    "German",
    "Spanish",
)
INDIA_CITIES_FOR_COUNTRY = frozenset({
    "Bengaluru",
    "Bangalore",
    "Mumbai",
    "Delhi",
    "New Delhi",
    "Delhi NCR",
    "NCR",
    "Gurugram",
    "Gurgaon",
    "Noida",
    "Hyderabad",
    "Pune",
    "Chennai",
    "Kolkata",
    "Ahmedabad",
    "Jaipur",
    "Chandigarh",
    "Kochi",
    "Indore",
    "Lucknow",
    "India",
})


class ResumeParseError(ValueError):
    """Raised when an uploaded resume cannot be validated or extracted."""


def _get_extension(filename: str) -> str:
    """Return lowercase file extension including leading dot."""
    idx = filename.rfind(".")
    return filename[idx:].lower() if idx != -1 else ""


def extract_text_from_bytes(data: bytes, filename: str, max_bytes: int) -> str:
    """Extract normalized plain text from PDF, DOCX, TXT, or MD resume bytes."""
    if not data:
        raise ResumeParseError("Uploaded resume file is empty.")
    if len(data) > max_bytes:
        raise ResumeParseError(
            f"Resume exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB."
        )

    ext = _get_extension(filename)
    if ext not in ALLOWED_EXTENSIONS:
        raise ResumeParseError(
            f"Unsupported resume format '{ext or 'none'}'. Allowed: .pdf, .docx, .txt, .md."
        )

    if ext == ".pdf":
        text = _extract_pdf_text(data)
    elif ext == ".docx":
        text = _extract_docx_text(data)
    else:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ResumeParseError("Text resume must be UTF-8 encoded.") from exc

    cleaned = "\n".join(line.strip() for line in text.splitlines() if line.strip())
    if len(cleaned) < 20:
        raise ResumeParseError(
            "Extracted resume text is too short or unreadable (scanned image PDFs need OCR)."
        )
    return cleaned


def _extract_pdf_text(data: bytes) -> str:
    """Extract ordered text and place embedded http/https hyperlinks inside the header."""
    try:
        with pymupdf.open(stream=data, filetype="pdf") as document:
            pages: list[str] = []
            extra_links: list[str] = []
            seen_links: set[str] = set()
            for page in document:
                page_text = str(page.get_text("text"))
                pages.append(page_text)
                for link in page.get_links():
                    uri = str(link.get("uri") or "").strip()
                    if (
                        uri.lower().startswith(("http://", "https://"))
                        and uri not in page_text
                        and uri.lower() not in seen_links
                    ):
                        seen_links.add(uri.lower())
                        extra_links.append(uri)
        combined = "\n".join(pages)
        if extra_links:
            # Place embedded profile links near the header so they do not enter later sections.
            lines = combined.splitlines()
            insert_at = min(2, len(lines))
            lines = lines[:insert_at] + extra_links + lines[insert_at:]
            combined = "\n".join(lines)
        return combined
    except Exception as exc:
        raise ResumeParseError(f"Failed to read PDF file: {exc}") from exc


def _extract_docx_text(data: bytes) -> str:
    """Extract paragraph and table text from a DOCX document using python-docx."""
    try:
        document = docx.Document(io.BytesIO(data))
        chunks: list[str] = [p.text for p in document.paragraphs if p.text.strip()]
        for table in document.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    chunks.append(row_text)
        return "\n".join(chunks)
    except Exception as exc:
        raise ResumeParseError(f"Failed to read DOCX file: {exc}") from exc


def term_present(text: str, term: str) -> bool:
    """Case-insensitive boundary-aware search supporting hyphenated terms and MD degree guards."""
    cleaned = term.strip()
    if not cleaned:
        return False
    if cleaned.upper() == "MD":
        return bool(MD_DEGREE_PATTERN.search(text))
    parts = [re.escape(part) for part in re.split(r"[\s-]+", cleaned) if part]
    if not parts:
        return False
    joined = r"[\s-]+".join(parts)
    pattern = re.compile(rf"(?<![A-Za-z0-9]){joined}(?![A-Za-z0-9])", re.IGNORECASE)
    return bool(pattern.search(text))


_term_present = term_present


def _split_into_sections(lines: list[str]) -> dict[str, list[str]]:
    """Group non-empty resume lines under canonical section buckets."""
    buckets: dict[str, list[str]] = {"header": []}
    current_section = "header"
    for line in lines:
        matched_section: str | None = None
        if line and line[0].isupper():
            normalized = line.strip(" :|-•").lower()
            if len(normalized) <= 45:
                for section, aliases in SECTION_ALIASES.items():
                    if normalized in aliases:
                        matched_section = section
                        break
        if matched_section is not None:
            current_section = matched_section
            buckets.setdefault(current_section, [])
        else:
            buckets.setdefault(current_section, []).append(line)
    return buckets


def _detect_sections(lines: list[str]) -> list[str]:
    """Identify canonical resume sections present in heading lines."""
    sections_map = _split_into_sections(lines)
    return [sec for sec in sections_map if sec != "header"]


def _estimate_years_experience(
    raw_text: str,
    sections_map: dict[str, list[str]],
) -> float:
    """Estimate years of work experience strictly from explicit claims or Experience section."""
    explicit_matches = [float(m.group(1)) for m in EXPLICIT_YEARS_PATTERN.finditer(raw_text)]
    if explicit_matches:
        return round(max(explicit_matches), 1)

    exp_lines = sections_map.get("experience", [])
    if not exp_lines:
        return 0.0
    exp_text = "\n".join(exp_lines)

    now = datetime.now(UTC)
    current_year = now.year
    current_ym = current_year * 12 + now.month
    spans: list[tuple[int, int]] = []
    for match in MONTH_OR_YEAR_RANGE_PATTERN.finditer(exp_text):
        start_month_tok, start_year_str, end_month_tok, end_token = match.groups()
        start_year = int(start_year_str)
        start_month = MONTH_MAP.get(start_month_tok.lower(), 1) if start_month_tok else 1
        end_token_lower = end_token.lower()
        if end_token_lower.isdigit():
            end_year = int(end_token_lower)
            end_month = MONTH_MAP.get(end_month_tok.lower(), 12) if end_month_tok else 12
            end_ym = end_year * 12 + end_month
        else:
            end_year = current_year
            end_ym = current_ym

        start_ym = start_year * 12 + start_month
        if 1975 <= start_year <= end_year <= current_year + 1 and start_ym <= end_ym:
            spans.append((start_ym, end_ym))

    if not spans:
        return 0.0

    # Merge overlapping month intervals so concurrent roles do not double-count.
    spans.sort()
    merged: list[tuple[int, int]] = [spans[0]]
    for start, end in spans[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end + 1:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))

    total_months = sum((end - start + 1) for start, end in merged)
    return round(total_months / 12.0, 1)


def _extract_section_skills(sections_map: dict[str, list[str]]) -> list[str]:
    """Parse structured skill tokens from dedicated Skills sections, joining wrapped lines."""
    raw_lines = sections_map.get("skills", [])
    merged_lines: list[str] = []
    for raw_line in raw_lines:
        stripped = raw_line.strip()
        if not stripped:
            continue
        is_bullet = stripped[0] in {"•", "-", "*", "▪", "‣", "◦"}
        if ":" not in stripped and not is_bullet and merged_lines:
            merged_lines[-1] = f"{merged_lines[-1]} {stripped}"
        else:
            merged_lines.append(stripped)

    extracted: list[str] = []
    seen_lower: set[str] = set()
    for line in merged_lines:
        cleaned_line = line.lstrip("•-*▪‣◦ ").strip()
        if ":" in cleaned_line:
            prefix, rest = cleaned_line.split(":", 1)
            if len(prefix.strip()) <= 30 and rest.strip():
                cleaned_line = rest.strip()
        for raw_token in re.split(r"[,;|/•]", cleaned_line):
            token = raw_token.strip(" .:-")
            if token.startswith("(") and token.endswith(")"):
                token = token[1:-1].strip()
            elif token.endswith(")") and "(" not in token:
                token = token[:-1].strip()
            words = token.split()
            if not token or len(token) > 55 or len(words) > 6:
                continue
            if token.isdigit():
                continue
            key = token.lower()
            if key not in seen_lower:
                seen_lower.add(key)
                extracted.append(token)
    return extracted


def _extract_section_certifications(sections_map: dict[str, list[str]]) -> list[str]:
    """Return clean certification titles extracted from Certifications sections."""
    return [c.name for c in _extract_detailed_certifications(sections_map, [])]


def _infer_link_label(url: str) -> str:
    """Infer a concise human label from a profile URL domain."""
    lower = url.lower()
    if "linkedin.com" in lower:
        return "LinkedIn"
    if "github.com" in lower:
        return "GitHub"
    if any(tok in lower for tok in (".github.io", "vercel.app", "netlify.app", "portfolio")):
        return "Portfolio"
    if "scholar.google" in lower:
        return "Google Scholar"
    if "orcid.org" in lower:
        return "ORCID"
    if "behance.net" in lower:
        return "Behance"
    if "dribbble.com" in lower:
        return "Dribbble"
    if "medium.com" in lower:
        return "Medium"
    return "Website"


def _education_degree_present(text: str, degree: str, *, in_edu_section: bool) -> bool:
    """Check whether an academic degree token appears without confusing AI 'LLM' for Law LL.M."""
    if degree.upper() == "LLM":
        if LLM_LAW_DEGREE_PATTERN.search(text):
            return True
        if in_edu_section and re.search(r"\b(?:law|legal)\b", text, re.IGNORECASE):
            return _term_present(text, "LLM")
        return False
    return _term_present(text, degree)


def _extract_phone(raw_text: str, lines: list[str]) -> str:
    """Extract a valid 10-15 digit phone number, prioritizing headers and rejecting dates/PINs."""
    search_scopes = ["\n".join(lines[:15]), raw_text]
    for scope in search_scopes:
        mobile_match = INDIAN_MOBILE_PATTERN.search(scope)
        if mobile_match:
            return re.sub(r"\s+", " ", mobile_match.group(0)).strip(" .,-")
        for match in PHONE_CANDIDATE_PATTERN.finditer(scope):
            cand = re.sub(r"\s+", " ", match.group(0)).strip(" .,-")
            if DATE_LIKE_PATTERN.match(cand) or YEAR_SPAN_COMPACT_PATTERN.match(cand):
                continue
            digits = re.sub(r"\D", "", cand)
            if 10 <= len(digits) <= 15:
                return cand
    return ""


def _extract_links(raw_text: str) -> list[ProfileLink]:
    """Extract normalized profile URLs and synthesize flagged links from bare usernames."""
    links: list[ProfileLink] = []
    seen_urls: set[str] = set()
    labels_present: set[str] = set()

    for match in HTTP_URL_PATTERN.finditer(raw_text):
        url = match.group(0).rstrip(".,;:")
        key = url.lower()
        if key not in seen_urls:
            seen_urls.add(key)
            label = _infer_link_label(url)
            labels_present.add(label.lower())
            links.append(ProfileLink(label=label, url=url, needs_confirmation=False))

    for match in BARE_PROFILE_URL_PATTERN.finditer(raw_text):
        bare = match.group(0).rstrip(".,;:")
        url = f"https://{bare}" if not bare.lower().startswith("http") else bare
        key = url.lower()
        if key not in seen_urls and not any(key in existing for existing in seen_urls):
            seen_urls.add(key)
            label = _infer_link_label(url)
            labels_present.add(label.lower())
            links.append(ProfileLink(label=label, url=url, needs_confirmation=False))

    if "github" not in labels_present:
        for match in GITHUB_USER_PATTERN.finditer(raw_text):
            username = match.group(1).strip("./@")
            if not username or username.lower() in USERNAME_STOP_WORDS:
                continue
            synth_url = f"https://github.com/{username}"
            if synth_url.lower() not in seen_urls:
                seen_urls.add(synth_url.lower())
                labels_present.add("github")
                links.append(ProfileLink(label="GitHub", url=synth_url, needs_confirmation=True))
                break

    if "linkedin" not in labels_present:
        for match in LINKEDIN_USER_PATTERN.finditer(raw_text):
            username = match.group(1).strip("./@")
            if not username or username.lower() in USERNAME_STOP_WORDS:
                continue
            synth_url = f"https://linkedin.com/in/{username}"
            if synth_url.lower() not in seen_urls:
                seen_urls.add(synth_url.lower())
                labels_present.add("linkedin")
                links.append(ProfileLink(label="LinkedIn", url=synth_url, needs_confirmation=True))
                break

    return links


def _extract_detailed_certifications(
    sections_map: dict[str, list[str]],
    credentials: list[str],
) -> list[CertificationEntry]:
    """Parse LinkedIn-style certification records, attaching date lines and skipping sub-bullets."""
    entries: list[CertificationEntry] = []
    seen_names: set[str] = set()
    cert_lines = sections_map.get("certifications", [])

    has_unbulleted_titles = any(
        line.strip()
        and line.strip()[0] not in {"•", "-", "*", "▪", "‣", "◦"}
        and not STANDALONE_CERT_DATE_PATTERN.match(line.strip())
        and not HTTP_URL_PATTERN.fullmatch(line.strip())
        for line in cert_lines
    )

    for raw_line in cert_lines:
        stripped = raw_line.strip()
        if not stripped:
            continue

        if HTTP_URL_PATTERN.fullmatch(stripped):
            url_val = stripped.rstrip(".,;:")
            if (
                _infer_link_label(url_val) not in PROFILE_ONLY_LABELS
                and entries
                and not entries[-1].credential_url
            ):
                entries[-1].credential_url = url_val
            continue

        if STANDALONE_CERT_DATE_PATTERN.match(stripped):
            cleaned_date = re.sub(r"^issued\s+", "", stripped, flags=re.IGNORECASE).strip()
            if entries and not entries[-1].issue_date:
                entries[-1].issue_date = cleaned_date
            continue

        if has_unbulleted_titles and stripped[0] in {"•", "-", "*", "▪", "‣", "◦"}:
            continue

        raw_entry = stripped.lstrip("•-*▪‣◦0123456789.) ").strip(" |-–—")
        if len(raw_entry) < 3 or len(raw_entry) > 140:
            continue

        cred_url = ""
        url_match = HTTP_URL_PATTERN.search(raw_entry)
        if url_match:
            cred_url = url_match.group(0).rstrip(".,;:")
            raw_entry = raw_entry.replace(url_match.group(0), "").strip(" |,-")

        issue_date = ""
        date_match = SINGLE_YEAR_IN_LINE.search(raw_entry)
        if date_match:
            issue_date = date_match.group(1)

        split_pat = r"\s*[|–—]\s*|\s+-\s+|\s+by\s+|\s+from\s+"
        parts = [p.strip() for p in re.split(split_pat, raw_entry) if p.strip()]
        name = parts[0] if parts else raw_entry
        issuing_org = ""
        for candidate in parts[1:]:
            if not STANDALONE_CERT_DATE_PATTERN.match(candidate):
                issuing_org = re.sub(
                    rf"\b(?:{MONTH_NAME_PATTERN}[\s.,-]+)?(?:19|20)\d{{2}}\b",
                    "",
                    candidate,
                    flags=re.IGNORECASE,
                ).strip(" (),-")
                if issuing_org:
                    break

        if not issuing_org and "," in name:
            left_part, right_part = name.rsplit(",", 1)
            right_clean = right_part.strip()
            if (
                left_part.strip()
                and 1 <= len(right_clean.split()) <= 5
                and len(right_clean) <= 45
                and not any(ch.isdigit() for ch in right_clean)
            ):
                name = left_part.strip()
                issuing_org = right_clean

        name = re.sub(
            rf"\(\s*(?:{MONTH_NAME_PATTERN}[\s.,-]+)?(?:19|20)\d{{2}}\s*\)",
            "",
            name,
            flags=re.IGNORECASE,
        ).strip(" ,-|")
        if not name or name.lower() in seen_names:
            continue
        seen_names.add(name.lower())
        entries.append(
            CertificationEntry(
                name=name,
                issuing_organization=issuing_org,
                issue_date=issue_date,
                credential_url=cred_url,
            )
        )

    for cred in credentials:
        cleaned = cred.strip()
        if not cleaned or cleaned.lower() in seen_names:
            continue
        if any(cleaned.lower() in existing for existing in seen_names):
            continue
        seen_names.add(cleaned.lower())
        entries.append(CertificationEntry(name=cleaned))

    return entries


def _extract_education_field(raw_line: str, degree: str) -> str:
    """Extract specialization/branch from a degree line without keeping dates or school names."""
    if not degree:
        return ""
    if " in " in raw_line.lower():
        after_in = re.split(r"\bin\b", raw_line, maxsplit=1, flags=re.IGNORECASE)[1]
        cleaned_field = re.split(r"[|,–—(\d]", after_in, maxsplit=1)[0].strip(" .-:")
        if cleaned_field and len(cleaned_field) <= 70:
            return cleaned_field

    segments = [s.strip() for s in re.split(r"\s*[|]\s*", raw_line) if s.strip()]
    for seg in segments:
        if not _education_degree_present(seg, degree, in_edu_section=True):
            continue
        if INSTITUTION_KEYWORDS_PATTERN.search(seg):
            continue
        deg_pat = r"\.".join(re.escape(part) for part in degree.split("."))
        remainder = re.sub(
            rf"(?<![A-Za-z0-9]){deg_pat}\.?(?![A-Za-z0-9])",
            "",
            seg,
            count=1,
            flags=re.IGNORECASE,
        ).strip(" .,:–—-")
        remainder = re.sub(r"\b(?:19|20)\d{2}\b", "", remainder).strip(" .,:–—-")
        if remainder.startswith("(") and remainder.endswith(")"):
            remainder = remainder[1:-1].strip()
        if remainder and len(remainder) <= 80 and not GRADE_PATTERN.search(remainder):
            return remainder
    return ""


def _flush_education_bucket(
    bucket: dict[str, str] | None,
    entries: list[EducationEntry],
    seen_keys: set[str],
) -> None:
    """Append a completed multi-line education bucket to entries if valid and unique."""
    if not bucket:
        return
    school = bucket.get("school", "").strip()
    degree = bucket.get("degree", "").strip()
    if not school and not degree:
        return
    end_year = bucket.get("end_year", "").strip()
    dedup_key = f"{degree.lower()}::{school.lower()}::{end_year.lower()}"
    if dedup_key in seen_keys:
        return
    seen_keys.add(dedup_key)
    entries.append(
        EducationEntry(
            school=school,
            degree=degree,
            field_of_study=bucket.get("field_of_study", "").strip(),
            start_year=bucket.get("start_year", "").strip(),
            end_year=end_year,
            grade=bucket.get("grade", "").strip(),
        )
    )


def _extract_detailed_education(
    sections_map: dict[str, list[str]],
    education_tokens: list[str],
) -> list[EducationEntry]:
    """Parse LinkedIn-style education records with multi-line block merging."""
    entries: list[EducationEntry] = []
    seen_keys: set[str] = set()
    known_city_set = {loc.lower() for loc in KNOWN_LOCATIONS}
    current: dict[str, str] | None = None

    for line in sections_map.get("education", []):
        raw_line = line.lstrip("•-*▪‣◦ ").strip()
        if len(raw_line) < 2:
            continue
        if raw_line.lower().strip(",.") in known_city_set:
            continue

        line_start = ""
        line_end = ""
        edu_span = EDU_DATE_RANGE_PATTERN.search(raw_line)
        if edu_span:
            line_start = edu_span.group(1).strip()
            line_end = edu_span.group(2).strip()
        else:
            single_years = SINGLE_YEAR_IN_LINE.findall(raw_line)
            if single_years:
                line_end = single_years[-1].strip()

        line_grade = ""
        grade_match = GRADE_PATTERN.search(raw_line)
        if grade_match:
            line_grade = (grade_match.group(1) or grade_match.group(2) or "").strip()

        line_degree = ""
        for deg in EDUCATION_PATTERNS:
            if _education_degree_present(raw_line, deg, in_edu_section=True):
                line_degree = deg
                break

        line_school = ""
        for seg in re.split(r"\s*[|]\s*", raw_line):
            seg_clean = seg.strip()
            if seg_clean and INSTITUTION_KEYWORDS_PATTERN.search(seg_clean):
                line_school = re.sub(r"\b(?:19|20)\d{2}\b", "", seg_clean).strip(" ()-,")
                break

        line_field = _extract_education_field(raw_line, line_degree)
        if not any((line_degree, line_school, line_start, line_end, line_grade)):
            continue

        starts_new_entry = current is not None and (
            (bool(line_degree) and bool(current.get("degree")))
            or (
                bool(line_school)
                and bool(current.get("school"))
                and (bool(current.get("degree")) or bool(current.get("end_year")))
            )
        )
        if starts_new_entry:
            _flush_education_bucket(current, entries, seen_keys)
            current = None

        if current is None:
            current = {}

        if line_school and not current.get("school"):
            current["school"] = line_school
        if line_degree and not current.get("degree"):
            current["degree"] = line_degree
        if line_field and not current.get("field_of_study"):
            current["field_of_study"] = line_field
        if line_start and not current.get("start_year"):
            current["start_year"] = line_start
        if line_end and not current.get("end_year"):
            current["end_year"] = line_end
        if line_grade and not current.get("grade"):
            current["grade"] = line_grade

    _flush_education_bucket(current, entries, seen_keys)

    represented_degrees = {e.degree.lower() for e in entries if e.degree}
    for deg in education_tokens:
        if deg.lower() not in represented_degrees:
            represented_degrees.add(deg.lower())
            entries.append(EducationEntry(degree=deg))

    return entries


def _extract_summary(
    sections_map: dict[str, list[str]],
    full_name: str,
) -> str:
    """Extract career summary strictly from Summary section or non-contact intro lines."""
    summary_lines = sections_map.get("summary", [])
    if summary_lines:
        return re.sub(r"\s+", " ", " ".join(summary_lines)).strip()[:600]

    header_lines: list[str] = []
    name_lower = full_name.strip().lower()
    for line in sections_map.get("header", []):
        stripped = line.strip()
        if not stripped or stripped.lower() == name_lower:
            continue
        if EMAIL_PATTERN.search(stripped) or HTTP_URL_PATTERN.search(stripped):
            continue
        lower = stripped.lower()
        if any(tok in lower for tok in ("linkedin:", "github:", "|")) and (
            _extract_phone(stripped, [stripped]) or "@" in stripped or "github" in lower
        ):
            continue
        if _extract_phone(stripped, [stripped]) and len(stripped) <= 30:
            continue
        header_lines.append(stripped)

    return re.sub(r"\s+", " ", " ".join(header_lines)).strip()[:400]


def _suggest_target_titles(
    skills: list[str],
    domains: list[str],
    target_titles: list[str],
) -> list[str]:
    """Deterministically propose searchable job titles from detected roles, skills, and domains."""
    suggested: list[str] = list(dict.fromkeys(target_titles))
    skills_lower = {s.lower() for s in skills}
    skills_blob = " ".join(skills_lower)

    def _add(title: str) -> None:
        if title not in suggested:
            suggested.append(title)

    has_gen_ai = any(
        tok in skills_blob
        for tok in (
            "rag",
            "retrieval-augmented",
            "langchain",
            "langgraph",
            "llm",
            "prompt engineering",
            "gemini",
        )
    )
    has_cv = any(
        tok in skills_blob
        for tok in ("yolov8", "opencv", "retinaface", "arcface", "gfpgan", "object detection")
    )
    has_ml = any(
        tok in skills_blob
        for tok in (
            "pytorch",
            "tensorflow",
            "scikit-learn",
            "machine learning",
            "deep learning",
            "nlp",
        )
    )
    has_backend = "python" in skills_lower and any(
        tok in skills_lower
        for tok in ("fastapi", "django", "flask", "rest api", "rest apis", "sql")
    )
    has_frontend = any(
        tok in skills_lower for tok in ("react", "next.js", "vue", "angular", "typescript")
    )
    has_devops = (
        sum(tok in skills_lower for tok in ("docker", "kubernetes", "aws", "azure", "gcp", "linux"))
        >= 2
    )
    data_tokens = ("sql", "tableau", "power bi", "pandas", "numpy", "excel")
    has_data = sum(tok in skills_lower for tok in data_tokens) >= 2

    if has_gen_ai:
        _add("AI/ML Engineer")
        _add("Generative AI Engineer")
        _add("LLM Engineer")
    if has_ml:
        _add("Machine Learning Engineer")
        _add("Data Scientist")
    if has_cv:
        _add("Computer Vision Engineer")
    if has_backend:
        _add("Backend Engineer")
        _add("Python Developer")
    if has_frontend and has_backend:
        _add("Full-Stack Engineer")
    elif has_frontend:
        _add("Frontend Engineer")
    if has_devops:
        _add("DevOps Engineer")
    if has_data and "Data Analyst" not in suggested:
        _add("Data Analyst")

    if not suggested:
        if "tech" in domains:
            _add("Software Engineer")
        if "human_resources" in domains:
            _add("HR Manager")
        if "finance_ops" in domains:
            _add("Financial Analyst")
        if "healthcare" in domains:
            _add("Clinical Research Associate")
        if "education_academia" in domains:
            _add("Assistant Professor")

    return suggested[:6]


def _infer_seniority(years: float, titles: list[str], raw_text: str) -> str:
    """Infer seniority tier deterministically from years and title keywords."""
    lowered = " ".join(titles).lower() + " " + raw_text[:600].lower()
    if "intern" in lowered and years < 1.0:
        return "intern"
    if "principal" in lowered or "professor" in lowered and "assistant" not in lowered:
        return "principal"
    if "associate professor" in lowered or "lead" in lowered or "manager" in lowered:
        return "lead"
    if years >= 7.0 or SENIOR_TITLE_PATTERN.search(lowered):
        return "senior"
    if years >= 3.0 or "assistant professor" in lowered:
        return "mid"
    if years > 0.0:
        return "junior"
    return "unspecified"


def _extract_full_name(lines: list[str]) -> str:
    """Heuristically extract the candidate's name from the top resume line."""
    all_section_words = {alias for aliases in SECTION_ALIASES.values() for alias in aliases}
    for line in lines[:3]:
        candidate = line.strip(" :|-•")
        if not candidate or "@" in candidate or any(ch.isdigit() for ch in candidate):
            continue
        if candidate.lower() in all_section_words:
            continue
        words = candidate.split()
        if 1 <= len(words) <= 4 and all(
            word.replace(".", "").isalpha() for word in words
        ):
            return candidate
    return ""


def parse_candidate_profile(raw_text: str) -> CandidateProfileData:
    """Build a structured, multi-domain CandidateProfileData deterministically."""
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    sections_map = _split_into_sections(lines)
    sections = [sec for sec in sections_map if sec != "header"]

    skills: list[str] = []
    skills_seen: set[str] = set()
    domains: list[str] = []
    credentials: list[str] = []
    creds_seen: set[str] = set()

    for domain_name, terms in DOMAIN_SKILLS.items():
        domain_matched = False
        for term in terms:
            if _term_present(raw_text, term):
                domain_matched = True
                if term.lower() not in skills_seen:
                    skills_seen.add(term.lower())
                    skills.append(term)
                if term in CREDENTIALS_SET and term.lower() not in creds_seen:
                    creds_seen.add(term.lower())
                    credentials.append(term)
        if domain_matched and domain_name not in domains:
            domains.append(domain_name)

    for term in CREDENTIALS_SET:
        if _term_present(raw_text, term) and term.lower() not in creds_seen:
            creds_seen.add(term.lower())
            credentials.append(term)

    for tok in _extract_section_skills(sections_map):
        if tok.lower() not in skills_seen:
            skills_seen.add(tok.lower())
            skills.append(tok)

    for cert in _extract_section_certifications(sections_map):
        if cert.lower() not in creds_seen:
            creds_seen.add(cert.lower())
            credentials.append(cert)

    title_scope_lines = (
        sections_map.get("header", [])
        + sections_map.get("summary", [])
        + sections_map.get("experience", [])
    )
    title_scope_text = "\n".join(title_scope_lines) if title_scope_lines else raw_text
    titles = [title for title in ROLE_TITLES if _term_present(title_scope_text, title)]
    if "AI/ML Engineer" in titles and "ML Engineer" in titles:
        titles = [t for t in titles if t != "ML Engineer"]

    edu_scope_lines = sections_map.get("education", [])
    has_edu_sec = bool(edu_scope_lines)
    edu_scope_text = "\n".join(edu_scope_lines) if has_edu_sec else raw_text
    education = [
        deg
        for deg in EDUCATION_PATTERNS
        if _education_degree_present(edu_scope_text, deg, in_edu_section=has_edu_sec)
    ]
    locations = [loc for loc in KNOWN_LOCATIONS if _term_present(raw_text, loc)]
    languages = [lang for lang in KNOWN_LANGUAGES if _term_present(raw_text, lang)]

    header_block = "\n".join(lines[:10])
    header_locs = [loc for loc in KNOWN_LOCATIONS if _term_present(header_block, loc)]
    current_location = header_locs[0] if header_locs else (locations[0] if locations else "")
    if current_location and current_location not in locations:
        locations.insert(0, current_location)

    preferred_countries = (
        ["IN"]
        if any(loc in INDIA_CITIES_FOR_COUNTRY for loc in locations)
        or _term_present(raw_text, "Telangana")
        or _term_present(raw_text, "Maharashtra")
        or _term_present(raw_text, "Karnataka")
        else []
    )

    work_modes: list[str] = []
    for mode in WORK_MODE_TERMS:
        if _term_present(raw_text, mode):
            normalized_mode = "onsite" if mode.lower() in {"onsite", "on-site"} else mode.lower()
            if normalized_mode not in work_modes:
                work_modes.append(normalized_mode)

    employment_types = ["full_time"]
    if _term_present(raw_text, "part-time") or _term_present(raw_text, "part time"):
        employment_types.append("part_time")
    if _term_present(raw_text, "contract"):
        employment_types.append("contract")

    include_global_remote = not (
        bool(domains) and "tech" not in domains and "remote" not in work_modes
    )

    email_match = EMAIL_PATTERN.search(raw_text)
    phone = _extract_phone(raw_text, lines)
    full_name = _extract_full_name(lines)
    years = _estimate_years_experience(raw_text, sections_map)
    seniority = _infer_seniority(years, titles, raw_text)
    summary_snippet = _extract_summary(sections_map, full_name)
    suggested_titles = _suggest_target_titles(skills, domains, titles)

    links = _extract_links(raw_text)
    certifications_detailed = _extract_detailed_certifications(sections_map, credentials)
    education_detailed = _extract_detailed_education(sections_map, education)

    return CandidateProfileData(
        full_name=full_name,
        email=email_match.group(0) if email_match else "",
        phone=phone,
        current_location=current_location,
        target_titles=titles,
        suggested_titles=suggested_titles,
        domains=domains,
        total_years_experience=years,
        seniority_tier=seniority,
        skills=skills,
        credentials=credentials,
        education=education,
        certifications_detailed=certifications_detailed,
        education_detailed=education_detailed,
        links=links,
        languages=languages,
        locations=locations,
        preferred_countries=preferred_countries,
        work_modes=work_modes,
        employment_types=employment_types,
        expected_salary_min=None,
        salary_currency="INR",
        notice_period="",
        include_global_remote_feeds=include_global_remote,
        sections_detected=sections,
        has_contact_email=bool(email_match),
        has_contact_phone=bool(phone),
        summary_snippet=summary_snippet,
    )
