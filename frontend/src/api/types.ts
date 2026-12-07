export interface UserResponse {
  id: string;
  email: string;
  display_name: string;
  avatar_url: string | null;
  created_at: string;
}

export interface CertificationEntry {
  name: string;
  issuing_organization: string;
  issue_date: string;
  expiration_date: string;
  credential_id: string;
  credential_url: string;
}

export interface EducationEntry {
  school: string;
  degree: string;
  field_of_study: string;
  start_year: string;
  end_year: string;
  grade: string;
}

export interface ProfileLink {
  label: string;
  url: string;
  needs_confirmation?: boolean;
}

export interface CandidateProfileData {
  full_name?: string;
  email?: string;
  phone?: string;
  current_location?: string;
  target_titles: string[];
  suggested_titles?: string[];
  domains: string[];
  total_years_experience: number;
  seniority_tier: string;
  skills: string[];
  credentials: string[];
  education: string[];
  certifications_detailed?: CertificationEntry[];
  education_detailed?: EducationEntry[];
  links?: ProfileLink[];
  languages?: string[];
  locations: string[];
  preferred_countries?: string[];
  work_modes: string[];
  employment_types?: string[];
  expected_salary_min?: number | null;
  salary_currency?: string;
  notice_period?: string;
  include_global_remote_feeds?: boolean;
  sections_detected: string[];
  has_contact_email: boolean;
  has_contact_phone: boolean;
  summary_snippet: string;
}

export interface CandidateProfileResponse {
  id: string;
  user_id: string;
  resume_id: string;
  profile: CandidateProfileData;
  updated_at: string;
}

export interface ResumeResponse {
  id: string;
  user_id: string;
  label: string;
  filename: string;
  mime_type: string;
  is_active: boolean;
  created_at: string;
  word_count: number;
}

export interface ResumeUploadResponse {
  resume: ResumeResponse;
  profile: CandidateProfileResponse;
}

export interface AtsScoreResponse {
  overall_score: number;
  grade: "strong" | "moderate" | "weak";
  subscores: {
    keywords: number;
    sections: number;
    impact: number;
    hygiene: number;
  };
  matched_keywords: string[];
  missing_required_keywords: string[];
  missing_preferred_keywords: string[];
  formatting_warnings: string[];
  recommendations: string[];
}

export interface SearchPresetFilters {
  domains: string[];
  target_titles: string[];
  excluded_titles: string[];
  allowed_work_modes: string[];
  allowed_countries: string[];
  allowed_cities: string[];
  employment_types: string[];
  min_salary: number | null;
  salary_currency: string;
  undisclosed_salary_policy: "allow" | "penalize" | "exclude";
  must_have_keywords: string[];
  nice_to_have_keywords: string[];
  excluded_keywords: string[];
  included_companies: string[];
  excluded_companies: string[];
  include_global_remote_feeds?: boolean;
  allowed_providers?: string[];
  excluded_providers?: string[];
  direct_only: boolean;
  freshness_days: number;
  strong_match_threshold: number;
  use_llm_judge: boolean;
  block_high_risk_scams?: boolean;
  min_trust_score?: number | null;
}

export interface SearchPresetResponse {
  id: string;
  user_id: string;
  name: string;
  filters: SearchPresetFilters;
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

export interface JobEvaluationSummary {
  id: string;
  verdict: "strong_match" | "stretch" | "reject";
  gate_failed_at: string | null;
  relevance_score: number;
  ats_score: number;
  matched_terms: string[];
  missing_requirements: string[];
  dealbreakers: string[];
  evaluated_at: string;
}

export interface JobFeedItem {
  id: string;
  canonical_url: string;
  source_urls: Array<{ provider: string; url: string }>;
  company: string;
  title: string;
  domain_category: string;
  location: string;
  country: string;
  state_region: string;
  city: string;
  work_mode: string;
  salary_min: number | null;
  salary_max: number | null;
  salary_currency: string | null;
  employment_type: string;
  seniority: string;
  description_text: string;
  is_agency: boolean;
  trust_score: number | null;
  trust_flags: string[];
  posted_at: string | null;
  last_seen_at: string;
  evaluation: JobEvaluationSummary | null;
}

export interface ScanJobsResponse {
  preset_id: string | null;
  fetched_count: number;
  inserted_count: number;
  deduplicated_count: number;
  evaluated_count: number;
  strong_match_count: number;
  stretch_count: number;
  reject_count: number;
  configured_providers_used: string[];
  message: string;
}

export interface JobFeedResponse {
  items: JobFeedItem[];
  total: number;
  page: number;
  page_size: number;
  has_more: boolean;
  counts_by_verdict: {
    strong_match: number;
    stretch: number;
    reject: number;
    unevaluated: number;
  };
}

export interface SalaryEstimateResponse {
  country: string;
  role: string;
  location: string;
  currency: string;
  salary_min: number | null;
  salary_median: number | null;
  salary_max: number | null;
  source: "adzuna_live" | "adzuna_cached" | "posting_range_fallback" | "unavailable";
  cached: boolean;
  sample_size: number;
}

export interface ProviderStatusItem {
  name: string;
  display_name: string;
  coverage: string;
  domains: string;
  requires_api_key: boolean;
  configured: boolean;
  monthly_quota: number | null;
}

export interface ProviderUsageItem {
  provider_name: string;
  display_name: string;
  configured: boolean;
  live_calls_today: number;
  live_calls_month: number;
  cached_hits_month: number;
  cache_hit_rate_pct: number;
  monthly_quota: number | null;
  remaining_quota: number | null;
  soft_warn_reached: boolean;
  hard_stop_reached: boolean;
  last_status_code: number | null;
  last_error: string | null;
  last_called_at: string | null;
}

export interface UsageDashboardResponse {
  generated_at: string;
  items: ProviderUsageItem[];
}

export type ApplicationStatus =
  | "saved"
  | "applied"
  | "interviewing"
  | "offer"
  | "rejected"
  | "archived";

export interface ApplicationResponse {
  id: string;
  user_id: string;
  canonical_job_id: string;
  evaluation_id: string | null;
  status: ApplicationStatus;
  company: string;
  title: string;
  location: string;
  canonical_url: string;
  jd_snapshot_text: string;
  ats_score_snapshot: number | null;
  notes: string;
  applied_at: string | null;
  updated_at: string;
}

export interface ApplicationListResponse {
  items: ApplicationResponse[];
  counts_by_status: Record<string, number>;
}

export interface AlertScheduleResponse {
  id: string;
  user_id: string;
  preset_id: string;
  preset_name: string;
  cron_expr: string;
  enabled: boolean;
  webhook_url: string | null;
  email_enabled: boolean;
  last_run_at: string | null;
  next_run_at: string | null;
}

export interface AlertDeliveryResponse {
  id: string;
  schedule_id: string;
  canonical_job_id: string;
  evaluation_id: string;
  company: string;
  title: string;
  location: string;
  canonical_url: string;
  relevance_score: number;
  channel: string;
  is_read: boolean;
  delivered_at: string;
}

export interface AlertInboxResponse {
  unread_count: number;
  items: AlertDeliveryResponse[];
}
