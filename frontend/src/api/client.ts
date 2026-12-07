import type {
  AlertDeliveryResponse,
  AlertInboxResponse,
  AlertScheduleResponse,
  ApplicationListResponse,
  ApplicationResponse,
  ApplicationStatus,
  AtsScoreResponse,
  CandidateProfileResponse,
  JobFeedResponse,
  ProviderStatusItem,
  ResumeResponse,
  ResumeUploadResponse,
  SalaryEstimateResponse,
  ScanJobsResponse,
  SearchPresetFilters,
  SearchPresetResponse,
  UsageDashboardResponse,
  UserResponse,
} from "./types";

const API_BASE = "/api/v1";

function readCsrfCookie(): string {
  const match = document.cookie.match(/(?:^|;\s*)jobradar_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers ?? {});
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const csrf = readCsrfCookie();
    if (csrf) {
      headers.set("X-CSRF-Token", csrf);
    }
  }
  if (!(init.body instanceof FormData) && init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const resp = await fetch(`${API_BASE}${path}`, {
    ...init,
    credentials: "include",
    headers,
  });

  if (!resp.ok) {
    let message = `HTTP ${resp.status}`;
    try {
      const errBody = (await resp.json()) as { detail?: string };
      if (errBody.detail) message = errBody.detail;
    } catch {
      // ignore non-JSON error bodies
    }
    throw new ApiError(resp.status, message);
  }
  if (resp.status === 204) {
    return undefined as T;
  }
  return (await resp.json()) as T;
}

export const api = {
  getMe: () => request<UserResponse>("/auth/me"),
  register: (payload: { email: string; display_name: string; password: string }) =>
    request<UserResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  login: (payload: { email: string; password: string }) =>
    request<UserResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  logout: () => request<{ status: string }>("/auth/logout", { method: "POST" }),

  listResumes: () => request<{ items: ResumeResponse[] }>("/resumes"),
  uploadResume: (file: File, label?: string) => {
    const form = new FormData();
    form.append("file", file);
    if (label) form.append("label", label);
    return request<ResumeUploadResponse>("/resumes/upload", { method: "POST", body: form });
  },
  activateResume: (id: string) =>
    request<ResumeResponse>(`/resumes/${id}/activate`, { method: "POST" }),
  reparseResume: (id: string) =>
    request<CandidateProfileResponse>(`/resumes/${id}/reparse`, { method: "POST" }),
  deleteResume: (id: string) => request<void>(`/resumes/${id}`, { method: "DELETE" }),
  scoreResumeAts: (
    id: string,
    payload: { jd_text: string; required_terms?: string[]; preferred_terms?: string[] },
  ) =>
    request<AtsScoreResponse>(`/resumes/${id}/ats-score`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getActiveProfile: () => request<CandidateProfileResponse>("/profiles/active"),
  updateProfile: (id: string, data: Partial<CandidateProfileResponse["profile"]>) =>
    request<CandidateProfileResponse>(`/profiles/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  syncProfileToPreset: (id: string) =>
    request<SearchPresetResponse>(`/profiles/${id}/sync-preset`, { method: "POST" }),

  listPresets: () => request<{ items: SearchPresetResponse[] }>("/presets"),
  createPreset: (payload: { name: string; filters: SearchPresetFilters; is_default: boolean }) =>
    request<SearchPresetResponse>("/presets", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deletePreset: (id: string) => request<void>(`/presets/${id}`, { method: "DELETE" }),

  listJobs: (params: Record<string, string | number | boolean | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== false) qs.set(k, String(v));
    });
    return request<JobFeedResponse>(`/jobs?${qs.toString()}`);
  },
  evaluateJobs: (presetId: string) =>
    request<{ evaluated_count: number; strong_match_count: number }>("/jobs/evaluate", {
      method: "POST",
      body: JSON.stringify({ preset_id: presetId }),
    }),
  scanJobs: (payload: {
    preset_id?: string | null;
    keywords?: string;
    location?: string;
    country?: string;
    include_global_remote_feeds?: boolean | null;
  }) =>
    request<ScanJobsResponse>("/jobs/scan", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getSalaryEstimate: (role: string, country = "in", location = "") => {
    const qs = new URLSearchParams({ role, country, location });
    return request<SalaryEstimateResponse>(`/salary?${qs.toString()}`);
  },

  listProviders: () => request<{ items: ProviderStatusItem[] }>("/providers"),
  ingestProviders: (payload: {
    keywords: string;
    location: string;
    country: string;
    providers?: string[];
    include_global_remote_feeds?: boolean;
    preset_id?: string | null;
  }) =>
    request<{ total_fetched: number; total_inserted: number; total_deduplicated: number }>(
      "/providers/ingest",
      { method: "POST", body: JSON.stringify(payload) },
    ),

  getUsageDashboard: () => request<UsageDashboardResponse>("/usage"),

  listApplications: (statusFilter?: ApplicationStatus) => {
    const qs = statusFilter ? `?status=${statusFilter}` : "";
    return request<ApplicationListResponse>(`/applications${qs}`);
  },
  createApplication: (payload: {
    canonical_job_id: string;
    evaluation_id?: string | null;
    status?: ApplicationStatus;
    notes?: string;
  }) =>
    request<ApplicationResponse>("/applications", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateApplication: (id: string, payload: { status?: ApplicationStatus; notes?: string }) =>
    request<ApplicationResponse>(`/applications/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteApplication: (id: string) => request<void>(`/applications/${id}`, { method: "DELETE" }),

  listSchedules: () => request<{ items: AlertScheduleResponse[] }>("/alerts/schedules"),
  createSchedule: (payload: { preset_id: string; cron_expr: string; webhook_url?: string }) =>
    request<AlertScheduleResponse>("/alerts/schedules", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateSchedule: (id: string, payload: { enabled?: boolean; cron_expr?: string }) =>
    request<AlertScheduleResponse>(`/alerts/schedules/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  deleteSchedule: (id: string) =>
    request<void>(`/alerts/schedules/${id}`, { method: "DELETE" }),
  runSchedule: (id: string) =>
    request<{ evaluated_count: number; new_alerts_created: number }>(
      `/alerts/schedules/${id}/run`,
      { method: "POST" },
    ),
  getAlertInbox: () => request<AlertInboxResponse>("/alerts/inbox"),
  markAlertRead: (id: string) =>
    request<AlertDeliveryResponse>(`/alerts/inbox/${id}/read`, { method: "POST" }),
};
