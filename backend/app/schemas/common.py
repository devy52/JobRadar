"""Core Pydantic v2 schemas for health, local auth, resumes, candidate profiles, and ATS scoring.

Purpose: Defines typed API contracts and deterministic domain-agnostic profile/ATS structures.
Inputs: API payloads and parsed service outputs.
Outputs: JSON-serializable Pydantic models with strict field validation.
Architecture role: Validation boundary between FastAPI endpoints, ORM models, and services.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Service health and JobRadar guardrail telemetry."""

    status: str
    app_name: str
    database_ok: bool
    scam_ml_enabled: bool
    llm_configured_providers: list[str]
    trust_scorer: str


class UserResponse(BaseModel):
    """Public profile of the currently authenticated local user."""

    id: uuid.UUID
    email: str
    display_name: str
    avatar_url: str | None = None
    created_at: datetime


class RegisterRequest(BaseModel):
    """Payload to register a new isolated local JobRadar account."""

    email: str = Field(min_length=3, max_length=320)
    display_name: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    """Payload to sign in to an existing local JobRadar account."""

    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)


class CertificationEntry(BaseModel):
    """LinkedIn-style structured license or certification record."""

    name: str
    issuing_organization: str = ""
    issue_date: str = ""
    expiration_date: str = ""
    credential_id: str = ""
    credential_url: str = ""


class EducationEntry(BaseModel):
    """LinkedIn-style structured education and degree record."""

    school: str = ""
    degree: str = ""
    field_of_study: str = ""
    start_year: str = ""
    end_year: str = ""
    grade: str = ""


class ProfileLink(BaseModel):
    """Candidate portfolio or professional profile link."""

    label: str = ""
    url: str
    needs_confirmation: bool = False


class CandidateProfileData(BaseModel):
    """Structured, domain-agnostic candidate profile extracted deterministically from a resume."""

    full_name: str = ""
    email: str = ""
    phone: str = ""
    current_location: str = ""
    target_titles: list[str] = Field(default_factory=list)
    suggested_titles: list[str] = Field(default_factory=list)
    domains: list[str] = Field(default_factory=list)
    total_years_experience: float = 0.0
    seniority_tier: str = "unspecified"
    skills: list[str] = Field(default_factory=list)
    credentials: list[str] = Field(default_factory=list)
    education: list[str] = Field(default_factory=list)
    certifications_detailed: list[CertificationEntry] = Field(default_factory=list)
    education_detailed: list[EducationEntry] = Field(default_factory=list)
    links: list[ProfileLink] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=list)
    preferred_countries: list[str] = Field(default_factory=list)
    work_modes: list[str] = Field(default_factory=list)
    employment_types: list[str] = Field(default_factory=list)
    expected_salary_min: float | None = Field(default=None, ge=0.0)
    salary_currency: str = "INR"
    notice_period: str = ""
    include_global_remote_feeds: bool = True
    sections_detected: list[str] = Field(default_factory=list)
    has_contact_email: bool = False
    has_contact_phone: bool = False
    summary_snippet: str = ""


class CandidateProfileResponse(BaseModel):
    """Persisted CandidateProfile returned to the client."""

    id: uuid.UUID
    user_id: uuid.UUID
    resume_id: uuid.UUID
    profile: CandidateProfileData
    updated_at: datetime


class CandidateProfileUpdate(BaseModel):
    """User-editable profile override payload."""

    full_name: str | None = None
    email: str | None = None
    phone: str | None = None
    current_location: str | None = None
    target_titles: list[str] | None = None
    suggested_titles: list[str] | None = None
    domains: list[str] | None = None
    total_years_experience: float | None = Field(default=None, ge=0.0, le=60.0)
    seniority_tier: str | None = None
    skills: list[str] | None = None
    credentials: list[str] | None = None
    education: list[str] | None = None
    certifications_detailed: list[CertificationEntry] | None = None
    education_detailed: list[EducationEntry] | None = None
    links: list[ProfileLink] | None = None
    languages: list[str] | None = None
    locations: list[str] | None = None
    preferred_countries: list[str] | None = None
    work_modes: list[str] | None = None
    employment_types: list[str] | None = None
    expected_salary_min: float | None = Field(default=None, ge=0.0)
    salary_currency: str | None = None
    notice_period: str | None = None
    include_global_remote_feeds: bool | None = None
    summary_snippet: str | None = None


class ResumeResponse(BaseModel):
    """Metadata summary of an uploaded resume version."""

    id: uuid.UUID
    user_id: uuid.UUID
    label: str
    filename: str
    mime_type: str
    is_active: bool
    created_at: datetime
    word_count: int


class ResumeUploadResponse(BaseModel):
    """Combined response returned after uploading and parsing a resume."""

    resume: ResumeResponse
    profile: CandidateProfileResponse


class ResumeListResponse(BaseModel):
    """List of resume versions belonging to the active user."""

    items: list[ResumeResponse]


class AtsScoreRequest(BaseModel):
    """Input payload for deterministic ATS scoring against a job description."""

    jd_text: str = Field(min_length=20)
    required_terms: list[str] | None = None
    preferred_terms: list[str] | None = None


class AtsSubscores(BaseModel):
    """Breakdown of deterministic ATS score components (each 0-100)."""

    keywords: int
    sections: int
    impact: int
    hygiene: int


class AtsScoreResponse(BaseModel):
    """Detailed deterministic ATS compatibility report."""

    overall_score: int
    grade: Literal["strong", "moderate", "weak"]
    subscores: AtsSubscores
    matched_keywords: list[str]
    missing_required_keywords: list[str]
    missing_preferred_keywords: list[str]
    formatting_warnings: list[str]
    recommendations: list[str]
