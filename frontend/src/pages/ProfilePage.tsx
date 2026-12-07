import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Award,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ExternalLink,
  GraduationCap,
  Link2,
  Pencil,
  Plus,
  RefreshCw,
  Sparkles,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { CertificationEntry, EducationEntry, ProfileLink } from "../api/types";
import {
  SingleAutocompleteInput,
  TagAutocompleteInput,
} from "../components/TagAutocompleteInput";
import {
  CERTIFICATION_SUGGESTIONS,
  CITY_SUGGESTIONS,
  COUNTRY_OPTIONS,
  EDUCATION_SUGGESTIONS,
  LANGUAGE_SUGGESTIONS,
  LINK_LABEL_SUGGESTIONS,
  PHONE_COUNTRY_CODES,
  ROLE_TITLE_SUGGESTIONS,
  SKILL_SUGGESTIONS,
  splitPhoneNumber,
} from "../data/suggestions";
import { ResumesPage } from "./ResumesPage";

const DOMAIN_CHOICES = [
  { id: "education_academia", label: "Education / Academia" },
  { id: "human_resources", label: "Human Resources" },
  { id: "finance_ops", label: "Finance & Ops" },
  { id: "healthcare", label: "Healthcare" },
  { id: "tech", label: "Tech & Engineering" },
  { id: "general", label: "General" },
];

const WORK_MODE_CHOICES = [
  { id: "onsite", label: "Onsite" },
  { id: "hybrid", label: "Hybrid" },
  { id: "remote", label: "Remote" },
];

const EMPLOYMENT_CHOICES = [
  { id: "full_time", label: "Full-Time" },
  { id: "part_time", label: "Part-Time" },
  { id: "contract", label: "Contract" },
  { id: "internship", label: "Internship" },
];

const SENIORITY_CHOICES = ["unspecified", "intern", "junior", "mid", "senior", "lead", "principal"];

const EMPTY_CERT: CertificationEntry = {
  name: "",
  issuing_organization: "",
  issue_date: "",
  expiration_date: "",
  credential_id: "",
  credential_url: "",
};

const EMPTY_EDU: EducationEntry = {
  school: "",
  degree: "",
  field_of_study: "",
  start_year: "",
  end_year: "",
  grade: "",
};

const EMPTY_LINK: ProfileLink = { label: "", url: "" };

function toggleItem(list: string[], item: string): string[] {
  return list.includes(item) ? list.filter((x) => x !== item) : [...list, item];
}

function normalizeUrl(raw: string): string {
  const trimmed = raw.trim();
  if (!trimmed) return "";
  if (/^https?:\/\//i.test(trimmed)) return trimmed;
  return `https://${trimmed}`;
}

export function ProfilePage() {
  const queryClient = useQueryClient();
  const [subTab, setSubTab] = useState<"profile" | "resumes">("profile");
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [label, setLabel] = useState("");
  const [banner, setBanner] = useState("");
  const [errorBanner, setErrorBanner] = useState("");

  // 01 // Identity & Contact
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phoneCountryIso, setPhoneCountryIso] = useState("IN");
  const [phoneLocal, setPhoneLocal] = useState("");
  const [currentLocation, setCurrentLocation] = useState("");
  const [summarySnippet, setSummarySnippet] = useState("");
  const [links, setLinks] = useState<ProfileLink[]>([]);
  const [showLinkForm, setShowLinkForm] = useState(false);
  const [linkEditIdx, setLinkEditIdx] = useState<number | null>(null);
  const [linkDraft, setLinkDraft] = useState<ProfileLink>(EMPTY_LINK);

  // 02 // Role & Domain
  const [domains, setDomains] = useState<string[]>([]);
  const [titles, setTitles] = useState<string[]>([]);
  const [suggestedTitles, setSuggestedTitles] = useState<string[]>([]);
  const [yearsExp, setYearsExp] = useState("0");

  // 03 // Skills
  const [skills, setSkills] = useState<string[]>([]);
  const [languages, setLanguages] = useState<string[]>([]);

  // 04 // LinkedIn-Style Education & Degrees
  const [educationDetailed, setEducationDetailed] = useState<EducationEntry[]>([]);
  const [showEduForm, setShowEduForm] = useState(false);
  const [eduEditIdx, setEduEditIdx] = useState<number | null>(null);
  const [eduDraft, setEduDraft] = useState<EducationEntry>(EMPTY_EDU);

  // 05 // LinkedIn-Style Certifications & Licenses
  const [certificationsDetailed, setCertificationsDetailed] = useState<CertificationEntry[]>([]);
  const [showCertForm, setShowCertForm] = useState(false);
  const [certEditIdx, setCertEditIdx] = useState<number | null>(null);
  const [certDraft, setCertDraft] = useState<CertificationEntry>(EMPTY_CERT);

  // 06 // Locations & Work Modes
  const [locations, setLocations] = useState<string[]>([]);
  const [workModes, setWorkModes] = useState<string[]>([]);
  const [expectedSalaryMin, setExpectedSalaryMin] = useState("");

  // Advanced Settings (collapsed by default)
  const [seniorityTier, setSeniorityTier] = useState("unspecified");
  const [preferredCountries, setPreferredCountries] = useState<string[]>(["IN"]);
  const [employmentTypes, setEmploymentTypes] = useState<string[]>(["full_time"]);
  const [noticePeriod, setNoticePeriod] = useState("");
  const [includeGlobalRemoteFeeds, setIncludeGlobalRemoteFeeds] = useState(true);

  const resumesQuery = useQuery({
    queryKey: ["resumes"],
    queryFn: api.listResumes,
  });

  const profileQuery = useQuery({
    queryKey: ["profile", "active"],
    queryFn: api.getActiveProfile,
    retry: false,
  });

  useEffect(() => {
    const p = profileQuery.data?.profile;
    if (!p) return;
    setFullName(p.full_name ?? "");
    setEmail(p.email ?? "");
    const parsedPhone = splitPhoneNumber(p.phone ?? "");
    setPhoneCountryIso(parsedPhone.iso);
    setPhoneLocal(parsedPhone.localNumber);
    setCurrentLocation(p.current_location ?? "");
    setSummarySnippet(p.summary_snippet ?? "");
    setLinks(p.links ?? []);
    setDomains(p.domains ?? []);
    setTitles(p.target_titles ?? []);
    setSuggestedTitles(p.suggested_titles ?? []);
    setYearsExp(String(p.total_years_experience ?? 0));
    setSeniorityTier(p.seniority_tier ?? "unspecified");
    setSkills(p.skills ?? []);

    if (p.certifications_detailed && p.certifications_detailed.length > 0) {
      setCertificationsDetailed(p.certifications_detailed);
    } else if (p.credentials && p.credentials.length > 0) {
      setCertificationsDetailed(p.credentials.map((name) => ({ ...EMPTY_CERT, name })));
    } else {
      setCertificationsDetailed([]);
    }

    if (p.education_detailed && p.education_detailed.length > 0) {
      setEducationDetailed(p.education_detailed);
    } else if (p.education && p.education.length > 0) {
      setEducationDetailed(p.education.map((degree) => ({ ...EMPTY_EDU, degree })));
    } else {
      setEducationDetailed([]);
    }

    setLanguages(p.languages ?? []);
    setLocations(p.locations ?? []);
    setPreferredCountries(p.preferred_countries ?? []);
    setWorkModes(p.work_modes ?? []);
    setEmploymentTypes(
      p.employment_types && p.employment_types.length > 0 ? p.employment_types : ["full_time"],
    );
    setExpectedSalaryMin(p.expected_salary_min != null ? String(p.expected_salary_min) : "");
    setNoticePeriod(p.notice_period ?? "");
    setIncludeGlobalRemoteFeeds(p.include_global_remote_feeds !== false);
  }, [profileQuery.data]);

  const buildUpdatePayload = () => {
    const derivedCredentials = Array.from(
      new Set(certificationsDetailed.map((c) => c.name.trim()).filter(Boolean)),
    );
    const derivedEducation = Array.from(
      new Set(
        educationDetailed
          .map((e) => e.degree.trim() || e.school.trim())
          .filter(Boolean),
      ),
    );
    const selectedDial =
      PHONE_COUNTRY_CODES.find((c) => c.iso === phoneCountryIso)?.dialCode ?? "+91";
    const fullPhone = phoneLocal.trim()
      ? phoneLocal.trim().startsWith("+")
        ? phoneLocal.trim()
        : `${selectedDial} ${phoneLocal.trim()}`
      : "";
    return {
      full_name: fullName.trim(),
      email: email.trim(),
      phone: fullPhone,
      current_location: currentLocation.trim(),
      summary_snippet: summarySnippet.trim(),
      links,
      domains,
      target_titles: titles,
      suggested_titles: suggestedTitles,
      total_years_experience: Number(yearsExp) || 0,
      seniority_tier: seniorityTier,
      skills,
      credentials: derivedCredentials,
      certifications_detailed: certificationsDetailed,
      education: derivedEducation,
      education_detailed: educationDetailed,
      languages,
      locations,
      preferred_countries: preferredCountries,
      work_modes: workModes,
      employment_types: employmentTypes,
      expected_salary_min: expectedSalaryMin.trim() ? Number(expectedSalaryMin) : null,
      salary_currency: "INR",
      notice_period: noticePeriod.trim(),
      include_global_remote_feeds: includeGlobalRemoteFeeds,
    };
  };

  const uploadMutation = useMutation({
    mutationFn: (file: File) => api.uploadResume(file, label || undefined),
    onSuccess: () => {
      setLabel("");
      setErrorBanner("");
      setBanner("RESUME PARSED // PROFILE DETAILS, LINKS, EDUCATION & CERTIFICATIONS UPDATED.");
      void queryClient.invalidateQueries({ queryKey: ["resumes"] });
      void queryClient.invalidateQueries({ queryKey: ["profile"] });
    },
    onError: (err: Error) => {
      setBanner("");
      setErrorBanner(err.message);
    },
  });

  const activateMutation = useMutation({
    mutationFn: api.activateResume,
    onSuccess: () => {
      setErrorBanner("");
      setBanner("ACTIVE RESUME SWITCHED // PROFILE REFRESHED.");
      void queryClient.invalidateQueries({ queryKey: ["resumes"] });
      void queryClient.invalidateQueries({ queryKey: ["profile"] });
    },
    onError: (err: Error) => setErrorBanner(err.message),
  });

  const deleteMutation = useMutation({
    mutationFn: api.deleteResume,
    onSuccess: () => {
      setErrorBanner("");
      setBanner("RESUME DELETED.");
      queryClient.removeQueries({ queryKey: ["profile"] });
      void queryClient.invalidateQueries({ queryKey: ["resumes"] });
      void queryClient.invalidateQueries({ queryKey: ["profile"] });
    },
    onError: (err: Error) => {
      setBanner("");
      setErrorBanner(err.message);
    },
  });

  const reparseMutation = useMutation({
    mutationFn: api.reparseResume,
    onSuccess: () => {
      setErrorBanner("");
      setBanner("RESUME RE-PARSED // SUMMARY, EDUCATION, CERTIFICATIONS & SUGGESTIONS UPDATED.");
      void queryClient.invalidateQueries({ queryKey: ["profile"] });
    },
    onError: (err: Error) => {
      setBanner("");
      setErrorBanner(err.message);
    },
  });

  const saveProfileMutation = useMutation({
    mutationFn: async () => {
      const id = profileQuery.data?.id;
      if (!id) throw new Error("Upload a resume first to initialize your profile.");
      return api.updateProfile(id, buildUpdatePayload());
    },
    onSuccess: () => {
      setErrorBanner("");
      setBanner("PROFILE SAVED.");
      void queryClient.invalidateQueries({ queryKey: ["profile"] });
    },
    onError: (err: Error) => {
      setBanner("");
      setErrorBanner(err.message);
    },
  });

  const saveAndSyncMutation = useMutation({
    mutationFn: async () => {
      const id = profileQuery.data?.id;
      if (!id) throw new Error("Upload a resume first to initialize your profile.");
      await api.updateProfile(id, buildUpdatePayload());
      return api.syncProfileToPreset(id);
    },
    onSuccess: (preset) => {
      setErrorBanner("");
      setBanner(`PROFILE SAVED & "${preset.name.toUpperCase()}" SYNCED FOR JOB SEARCH.`);
      void queryClient.invalidateQueries({ queryKey: ["profile"] });
      void queryClient.invalidateQueries({ queryKey: ["presets"] });
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
    onError: (err: Error) => {
      setBanner("");
      setErrorBanner(err.message);
    },
  });

  function saveCertDraft() {
    if (!certDraft.name.trim()) return;
    const cleaned: CertificationEntry = {
      name: certDraft.name.trim(),
      issuing_organization: certDraft.issuing_organization.trim(),
      issue_date: certDraft.issue_date.trim(),
      expiration_date: certDraft.expiration_date.trim(),
      credential_id: certDraft.credential_id.trim(),
      credential_url: normalizeUrl(certDraft.credential_url),
    };
    setCertificationsDetailed((prev) =>
      certEditIdx !== null ? prev.map((c, idx) => (idx === certEditIdx ? cleaned : c)) : [...prev, cleaned],
    );
    setCertDraft(EMPTY_CERT);
    setCertEditIdx(null);
    setShowCertForm(false);
  }

  function saveEduDraft() {
    if (!eduDraft.school.trim() && !eduDraft.degree.trim()) return;
    const cleaned: EducationEntry = {
      school: eduDraft.school.trim(),
      degree: eduDraft.degree.trim(),
      field_of_study: eduDraft.field_of_study.trim(),
      start_year: eduDraft.start_year.trim(),
      end_year: eduDraft.end_year.trim(),
      grade: eduDraft.grade.trim(),
    };
    setEducationDetailed((prev) =>
      eduEditIdx !== null ? prev.map((e, idx) => (idx === eduEditIdx ? cleaned : e)) : [...prev, cleaned],
    );
    setEduDraft(EMPTY_EDU);
    setEduEditIdx(null);
    setShowEduForm(false);
  }

  function saveLinkDraft() {
    const cleanUrl = normalizeUrl(linkDraft.url);
    if (!cleanUrl) return;
    const cleanLabel = linkDraft.label.trim() || "Website";
    const cleaned: ProfileLink = { label: cleanLabel, url: cleanUrl, needs_confirmation: false };
    setLinks((prev) =>
      linkEditIdx !== null ? prev.map((l, idx) => (idx === linkEditIdx ? cleaned : l)) : [...prev, cleaned],
    );
    setLinkDraft(EMPTY_LINK);
    setLinkEditIdx(null);
    setShowLinkForm(false);
  }

  const resumes = resumesQuery.data?.items ?? [];
  const profileId = !profileQuery.isError ? profileQuery.data?.id : undefined;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="font-mono text-[11px] uppercase tracking-[0.2em] text-neutral-500">
            02 // CANDIDATE PROFILE &amp; RESUMES
          </div>
          <h1 className="font-ndot text-3xl text-white tracking-wider mt-1">PROFILE</h1>
        </div>
        <div className="inline-flex rounded-full bg-[#0A0A0A] border border-[#262626] p-1 font-mono text-xs uppercase tracking-wider">
          <button
            type="button"
            onClick={() => setSubTab("profile")}
            className={`px-4 py-2 rounded-full transition ${
              subTab === "profile"
                ? "bg-white text-black font-semibold"
                : "text-neutral-400 hover:text-white"
            }`}
          >
            Profile Details
          </button>
          <button
            type="button"
            onClick={() => setSubTab("resumes")}
            className={`px-4 py-2 rounded-full transition ${
              subTab === "resumes"
                ? "bg-white text-black font-semibold"
                : "text-neutral-400 hover:text-white"
            }`}
          >
            Resumes &amp; ATS
          </button>
        </div>
      </div>

      {subTab === "resumes" ? (
        <ResumesPage />
      ) : (
        <div className="space-y-6">
          {banner && (
            <div className="rounded-xl border border-neutral-700 bg-[#141414] px-4 py-3 font-mono text-xs text-white flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-[#D71921] inline-block shrink-0" />
              {banner}
            </div>
          )}

          {errorBanner && (
            <div className="rounded-xl border border-[#D71921]/60 bg-[#D71921]/10 px-4 py-3 font-mono text-xs text-red-200">
              {errorBanner}
            </div>
          )}

          {/* Resume Upload Widget */}
          <div className="nothing-card p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="font-mono text-xs uppercase tracking-[0.15em] text-neutral-400">
                  RESUME SOURCE // PDF, DOCX, TXT, MD
                </div>
                <h2 className="text-base font-semibold text-white mt-0.5">
                  Upload Resume to Auto-Fill Profile
                </h2>
              </div>
              <div className="font-mono text-[11px] text-neutral-500 uppercase">
                {resumes.length} VERSION{resumes.length === 1 ? "" : "S"} STORED
              </div>
            </div>

            <div className="flex flex-wrap gap-3">
              <input
                type="text"
                placeholder="Version label (e.g. Software Engineer CV)"
                value={label}
                onChange={(e) => setLabel(e.target.value)}
                className="nothing-input flex-1 min-w-[220px] px-3.5 py-2.5 text-sm"
              />
              <label className="nothing-btn-red px-5 py-2.5 inline-flex items-center gap-2 cursor-pointer">
                <Upload className="w-4 h-4" />
                {uploadMutation.isPending ? "PARSING..." : "UPLOAD & PARSE"}
                <input
                  type="file"
                  accept=".pdf,.docx,.txt,.md"
                  className="hidden"
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (file) uploadMutation.mutate(file);
                  }}
                />
              </label>
            </div>

            {resumes.length > 0 && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-2">
                {resumes.map((r) => (
                  <div
                    key={r.id}
                    className="flex items-center justify-between rounded-xl border border-[#262626] bg-[#0A0A0A] px-4 py-3 text-sm"
                  >
                    <div className="min-w-0">
                      <div className="font-medium text-white flex items-center gap-2 truncate">
                        {r.is_active && (
                          <span className="w-2 h-2 rounded-full bg-[#D71921] shrink-0" />
                        )}
                        <span className="truncate">{r.label}</span>
                      </div>
                      <div className="font-mono text-[11px] text-neutral-500 mt-0.5 truncate">
                        {r.filename} // {r.word_count} WORDS
                      </div>
                    </div>
                    <div className="flex items-center gap-3 shrink-0 ml-3">
                      <button
                        type="button"
                        disabled={reparseMutation.isPending}
                        onClick={() => reparseMutation.mutate(r.id)}
                        className="inline-flex items-center gap-1 font-mono text-[11px] uppercase text-neutral-300 hover:text-white disabled:opacity-50 transition"
                        aria-label={`Re-parse resume ${r.label}`}
                      >
                        <RefreshCw className="w-3 h-3" />
                        <span>{reparseMutation.isPending ? "..." : "Re-parse"}</span>
                      </button>
                      {!r.is_active && (
                        <button
                          type="button"
                          onClick={() => activateMutation.mutate(r.id)}
                          className="font-mono text-[11px] uppercase tracking-wider text-neutral-300 hover:text-white underline"
                        >
                          Activate
                        </button>
                      )}
                      <button
                        type="button"
                        disabled={deleteMutation.isPending}
                        onClick={() => deleteMutation.mutate(r.id)}
                        className="inline-flex items-center gap-1 font-mono text-[11px] uppercase text-neutral-400 hover:text-[#D71921] disabled:opacity-50 transition"
                        aria-label={`Delete resume ${r.label}`}
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                        <span>Delete</span>
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {!profileId ? (
            <div className="nothing-card p-10 text-center space-y-2">
              <div className="font-ndot text-xl text-white tracking-wider">
                NO ACTIVE PROFILE YET
              </div>
              <p className="text-sm text-neutral-400">
                Upload a `.pdf`, `.docx`, or `.txt` resume above to populate your profile
                automatically.
              </p>
            </div>
          ) : (
            <div className="space-y-6">
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                {/* 01 // Identity, Contact & Links */}
                <div className="nothing-card p-6 space-y-4">
                  <div className="font-mono text-xs uppercase tracking-[0.15em] text-neutral-400">
                    01 // IDENTITY, CONTACT &amp; LINKS
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block font-mono text-[11px] uppercase text-neutral-400 mb-1">
                        Full Name
                      </label>
                      <input
                        type="text"
                        value={fullName}
                        onChange={(e) => setFullName(e.target.value)}
                        placeholder="Candidate Name"
                        className="nothing-input w-full px-3 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label className="block font-mono text-[11px] uppercase text-neutral-400 mb-1">
                        Email Address
                      </label>
                      <input
                        type="email"
                        value={email}
                        onChange={(e) => setEmail(e.target.value)}
                        placeholder="email@example.com"
                        className="nothing-input w-full px-3 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label className="block font-mono text-[11px] uppercase text-neutral-400 mb-1">
                        Phone Number
                      </label>
                      <div className="flex items-stretch gap-2">
                        <select
                          aria-label="Phone Country Code"
                          value={phoneCountryIso}
                          onChange={(e) => setPhoneCountryIso(e.target.value)}
                          className="nothing-input px-2.5 py-2 text-sm shrink-0"
                        >
                          {PHONE_COUNTRY_CODES.map((c) => (
                            <option key={c.iso} value={c.iso} className="bg-black text-white">
                              {c.flag} {c.dialCode} ({c.name})
                            </option>
                          ))}
                        </select>
                        <input
                          type="text"
                          aria-label="Phone Number"
                          value={phoneLocal}
                          onChange={(e) => {
                            const val = e.target.value;
                            if (val.trim().startsWith("+")) {
                              const parsed = splitPhoneNumber(val);
                              setPhoneCountryIso(parsed.iso);
                              setPhoneLocal(parsed.localNumber);
                            } else {
                              setPhoneLocal(val);
                            }
                          }}
                          placeholder="9908745652"
                          className="nothing-input w-full min-w-0 px-3 py-2 text-sm"
                        />
                      </div>
                    </div>
                    <div>
                      <label className="block font-mono text-[11px] uppercase text-neutral-400 mb-1">
                        Current City
                      </label>
                      <SingleAutocompleteInput
                        value={currentLocation}
                        onChange={setCurrentLocation}
                        suggestions={CITY_SUGGESTIONS}
                        placeholder="Type city..."
                        className="px-3 py-2 text-sm"
                      />
                    </div>
                  </div>

                  <div>
                    <label className="block font-mono text-[11px] uppercase text-neutral-400 mb-1">
                      Career Headline / Summary
                    </label>
                    <textarea
                      rows={3}
                      value={summarySnippet}
                      onChange={(e) => setSummarySnippet(e.target.value)}
                      className="nothing-input w-full px-3 py-2 text-sm"
                    />
                  </div>

                  {/* Profile & Portfolio Links */}
                  <div className="pt-1 space-y-2.5 border-t border-[#222222]">
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-[11px] uppercase text-neutral-400 inline-flex items-center gap-1.5">
                        <Link2 className="w-3.5 h-3.5" />
                        Links &amp; Profiles
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          setLinkEditIdx(null);
                          setLinkDraft(EMPTY_LINK);
                          setShowLinkForm((v) => !v);
                        }}
                        className="font-mono text-[11px] uppercase text-white hover:text-[#D71921] inline-flex items-center gap-1 transition"
                      >
                        <Plus className="w-3.5 h-3.5" />
                        Add Link
                      </button>
                    </div>

                    {showLinkForm && (
                      <div className="rounded-xl border border-[#2A2A2A] bg-[#0A0A0A] p-3 space-y-2">
                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                          <SingleAutocompleteInput
                            value={linkDraft.label}
                            onChange={(val) => setLinkDraft((d) => ({ ...d, label: val }))}
                            suggestions={LINK_LABEL_SUGGESTIONS}
                            placeholder="Label (e.g. GitHub)"
                            className="px-3 py-1.5 text-xs"
                          />
                          <input
                            type="url"
                            value={linkDraft.url}
                            onChange={(e) => setLinkDraft((d) => ({ ...d, url: e.target.value }))}
                            placeholder="https://github.com/username"
                            className="nothing-input sm:col-span-2 px-3 py-1.5 text-xs"
                          />
                        </div>
                        <div className="flex justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => {
                              setShowLinkForm(false);
                              setLinkEditIdx(null);
                              setLinkDraft(EMPTY_LINK);
                            }}
                            className="nothing-btn-ghost px-3 py-1 text-[11px]"
                          >
                            Cancel
                          </button>
                          <button
                            type="button"
                            onClick={saveLinkDraft}
                            className="nothing-btn-primary px-3 py-1 text-[11px]"
                          >
                            {linkEditIdx !== null ? "Update Link" : "Save Link"}
                          </button>
                        </div>
                      </div>
                    )}

                    {links.length === 0 ? (
                      <div className="text-xs text-neutral-500">
                        No links detected yet. Add LinkedIn, GitHub, or portfolio URLs above.
                      </div>
                    ) : (
                      <div className="space-y-2">
                        {links.some((l) => !l.needs_confirmation) && (
                          <div className="flex flex-wrap gap-2">
                            {links.map((item, idx) =>
                              item.needs_confirmation ? null : (
                                <div
                                  key={`${item.url}-${idx}`}
                                  className="inline-flex items-center gap-2 rounded-full border border-[#2C2C30] bg-[#161618] px-3 py-1.5 text-xs"
                                >
                                  <a
                                    href={item.url}
                                    target="_blank"
                                    rel="noreferrer"
                                    className="inline-flex items-center gap-1.5 text-white hover:text-[#D71921] transition"
                                  >
                                    <span className="font-mono text-[11px] uppercase text-neutral-400">
                                      {item.label || "Link"}:
                                    </span>
                                    <span className="max-w-[190px] truncate">{item.url}</span>
                                    <ExternalLink className="w-3 h-3 shrink-0" />
                                  </a>
                                  <button
                                    type="button"
                                    onClick={() => {
                                      setLinkDraft({ ...item, needs_confirmation: false });
                                      setLinkEditIdx(idx);
                                      setShowLinkForm(true);
                                    }}
                                    aria-label={`Edit link ${item.label || item.url}`}
                                    className="text-neutral-500 hover:text-white transition"
                                  >
                                    <Pencil className="w-3 h-3" />
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() =>
                                      setLinks((prev) => prev.filter((_, i) => i !== idx))
                                    }
                                    aria-label={`Remove link ${item.label || item.url}`}
                                    className="text-neutral-500 hover:text-[#D71921] transition"
                                  >
                                    <X className="w-3 h-3" />
                                  </button>
                                </div>
                              ),
                            )}
                          </div>
                        )}

                        {links.map((item, idx) =>
                          !item.needs_confirmation ? null : (
                            <div
                              key={`confirm-${item.url}-${idx}`}
                              className="rounded-xl border border-amber-700/60 bg-amber-950/20 px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs"
                            >
                              <div className="space-y-0.5 min-w-0">
                                <div className="font-mono text-[11px] text-amber-300">
                                  Auto-generated from resume username — is this {item.label} URL
                                  correct?
                                </div>
                                <a
                                  href={item.url}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="inline-flex items-center gap-1 text-white hover:underline truncate max-w-full"
                                >
                                  <span className="truncate">{item.url}</span>
                                  <ExternalLink className="w-3 h-3 shrink-0" />
                                </a>
                              </div>
                              <div className="flex items-center gap-2 shrink-0">
                                <button
                                  type="button"
                                  onClick={() =>
                                    setLinks((prev) =>
                                      prev.map((l, i) =>
                                        i === idx ? { ...l, needs_confirmation: false } : l,
                                      ),
                                    )
                                  }
                                  className="nothing-btn-primary px-2.5 py-1 text-[11px]"
                                >
                                  Confirm
                                </button>
                                <button
                                  type="button"
                                  onClick={() => {
                                    setLinkDraft({ ...item, needs_confirmation: false });
                                    setLinkEditIdx(idx);
                                    setShowLinkForm(true);
                                  }}
                                  className="nothing-btn-ghost px-2.5 py-1 text-[11px]"
                                >
                                  Edit
                                </button>
                                <button
                                  type="button"
                                  onClick={() =>
                                    setLinks((prev) => prev.filter((_, i) => i !== idx))
                                  }
                                  className="font-mono text-[11px] text-neutral-400 hover:text-[#D71921]"
                                >
                                  Remove
                                </button>
                              </div>
                            </div>
                          ),
                        )}
                      </div>
                    )}
                  </div>
                </div>

                {/* 02 // Target Roles & Domains */}
                <div className="nothing-card p-6 space-y-4">
                  <div className="font-mono text-xs uppercase tracking-[0.15em] text-neutral-400">
                    02 // TARGET ROLES &amp; DOMAINS
                  </div>
                  <div>
                    <label className="block font-mono text-[11px] uppercase text-neutral-400 mb-2">
                      Target Domains
                    </label>
                    <div className="flex flex-wrap gap-2">
                      {DOMAIN_CHOICES.map((d) => {
                        const active = domains.includes(d.id);
                        return (
                          <button
                            key={d.id}
                            type="button"
                            onClick={() => setDomains((prev) => toggleItem(prev, d.id))}
                            className={`px-3 py-1.5 rounded-full font-mono text-xs border transition ${
                              active
                                ? "bg-white text-black border-white font-semibold"
                                : "bg-[#0A0A0A] text-neutral-300 border-[#2A2A2A] hover:border-neutral-500"
                            }`}
                          >
                            {d.label}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  <TagAutocompleteInput
                    id="profile-target-titles"
                    label="Target Job Titles"
                    values={titles}
                    onChange={setTitles}
                    suggestions={ROLE_TITLE_SUGGESTIONS}
                    placeholder="Type a role title..."
                  />

                  {suggestedTitles.some(
                    (st) => !titles.some((t) => t.toLowerCase() === st.toLowerCase()),
                  ) && (
                    <div className="rounded-xl border border-[#262626] bg-[#0A0A0A] p-3 space-y-2">
                      <div className="font-mono text-[11px] text-neutral-300">
                        Suggested job titles from your resume — click to add to your search:
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {suggestedTitles
                          .filter(
                            (st) => !titles.some((t) => t.toLowerCase() === st.toLowerCase()),
                          )
                          .map((st) => (
                            <button
                              key={st}
                              type="button"
                              onClick={() => setTitles((prev) => [...prev, st])}
                              className="inline-flex items-center gap-1 rounded-full border border-[#343438] bg-[#161618] hover:border-white hover:text-white px-2.5 py-1 text-xs font-mono text-neutral-200 transition"
                            >
                              <Plus className="w-3 h-3 text-[#D71921]" />
                              <span>{st}</span>
                            </button>
                          ))}
                      </div>
                    </div>
                  )}

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block font-mono text-[11px] uppercase text-neutral-400 mb-1">
                        Work Experience (Years)
                      </label>
                      <input
                        type="number"
                        min="0"
                        max="60"
                        step="0.5"
                        value={yearsExp}
                        onChange={(e) => setYearsExp(e.target.value)}
                        className="nothing-input w-full px-3 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label className="block font-mono text-[11px] uppercase text-neutral-400 mb-1">
                        Min Expected Annual Salary
                      </label>
                      <input
                        type="number"
                        min="0"
                        value={expectedSalaryMin}
                        onChange={(e) => setExpectedSalaryMin(e.target.value)}
                        placeholder="e.g. 600000"
                        className="nothing-input w-full px-3 py-2 text-sm"
                      />
                    </div>
                  </div>
                </div>

                {/* 03 // LinkedIn-Style Education & Degrees */}
                <div className="nothing-card p-6 space-y-4">
                  <div className="flex items-center justify-between">
                    <div className="font-mono text-xs uppercase tracking-[0.15em] text-neutral-400 inline-flex items-center gap-1.5">
                      <GraduationCap className="w-4 h-4" />
                      03 // EDUCATION &amp; DEGREES
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        setEduEditIdx(null);
                        setEduDraft(EMPTY_EDU);
                        setShowEduForm((v) => !v);
                      }}
                      className="nothing-btn-ghost px-3 py-1.5 text-[11px] inline-flex items-center gap-1"
                    >
                      <Plus className="w-3.5 h-3.5" />
                      Add Education
                    </button>
                  </div>

                  {showEduForm && (
                    <div className="rounded-xl border border-[#2C2C30] bg-[#0A0A0A] p-4 space-y-3">
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                        <input
                          type="text"
                          value={eduDraft.school}
                          onChange={(e) =>
                            setEduDraft((d) => ({ ...d, school: e.target.value }))
                          }
                          placeholder="School / University (e.g. Delhi University)"
                          className="nothing-input px-3 py-2 text-xs sm:col-span-2"
                        />
                        <SingleAutocompleteInput
                          value={eduDraft.degree}
                          onChange={(val) => setEduDraft((d) => ({ ...d, degree: val }))}
                          suggestions={EDUCATION_SUGGESTIONS}
                          placeholder="Degree (e.g. B.Tech, M.Sc, MBA)"
                          className="px-3 py-2 text-xs"
                        />
                        <input
                          type="text"
                          value={eduDraft.field_of_study}
                          onChange={(e) =>
                            setEduDraft((d) => ({ ...d, field_of_study: e.target.value }))
                          }
                          placeholder="Field of Study (e.g. Computer Science)"
                          className="nothing-input px-3 py-2 text-xs"
                        />
                        <input
                          type="text"
                          value={eduDraft.start_year}
                          onChange={(e) =>
                            setEduDraft((d) => ({ ...d, start_year: e.target.value }))
                          }
                          placeholder="Start Year (e.g. 2020)"
                          className="nothing-input px-3 py-2 text-xs"
                        />
                        <input
                          type="text"
                          value={eduDraft.end_year}
                          onChange={(e) =>
                            setEduDraft((d) => ({ ...d, end_year: e.target.value }))
                          }
                          placeholder="End Year (e.g. 2024)"
                          className="nothing-input px-3 py-2 text-xs"
                        />
                        <input
                          type="text"
                          value={eduDraft.grade}
                          onChange={(e) =>
                            setEduDraft((d) => ({ ...d, grade: e.target.value }))
                          }
                          placeholder="Grade / CGPA (optional)"
                          className="nothing-input px-3 py-2 text-xs sm:col-span-2"
                        />
                      </div>
                      <div className="flex justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            setShowEduForm(false);
                            setEduEditIdx(null);
                            setEduDraft(EMPTY_EDU);
                          }}
                          className="nothing-btn-ghost px-3 py-1.5 text-xs"
                        >
                          Cancel
                        </button>
                        <button
                          type="button"
                          onClick={saveEduDraft}
                          className="nothing-btn-primary px-4 py-1.5 text-xs"
                        >
                          {eduEditIdx !== null ? "Update Education" : "Save Education"}
                        </button>
                      </div>
                    </div>
                  )}

                  {educationDetailed.length === 0 ? (
                    <div className="rounded-xl border border-dashed border-[#262626] p-4 text-xs text-neutral-500">
                      No education entries added yet. Click &ldquo;Add Education&rdquo; to add
                      school, degree, field of study, and graduation years.
                    </div>
                  ) : (
                    <div className="space-y-2.5">
                      {educationDetailed.map((edu, idx) => (
                        <div
                          key={`${edu.school}-${edu.degree}-${idx}`}
                          className="rounded-xl border border-[#262626] bg-[#0A0A0A] px-4 py-3 flex items-start justify-between gap-3"
                        >
                          <div className="space-y-0.5 min-w-0">
                            <div className="text-sm font-semibold text-white">
                              {edu.school || edu.degree || "Degree"}
                            </div>
                            <div className="text-xs text-neutral-300">
                              {[edu.degree, edu.field_of_study].filter(Boolean).join(" — ") ||
                                "Degree details"}
                            </div>
                            {(edu.start_year || edu.end_year || edu.grade) && (
                              <div className="font-mono text-[11px] text-neutral-500">
                                {[
                                  edu.start_year || edu.end_year
                                    ? `${edu.start_year || "?"} - ${edu.end_year || "Present"}`
                                    : "",
                                  edu.grade ? `Grade: ${edu.grade}` : "",
                                ]
                                  .filter(Boolean)
                                  .join(" // ")}
                              </div>
                            )}
                          </div>
                          <div className="flex items-center gap-2 shrink-0">
                            <button
                              type="button"
                              onClick={() => {
                                setEduDraft(edu);
                                setEduEditIdx(idx);
                                setShowEduForm(true);
                              }}
                              aria-label={`Edit education ${edu.school || edu.degree}`}
                              className="text-neutral-400 hover:text-white transition"
                            >
                              <Pencil className="w-3.5 h-3.5" />
                            </button>
                            <button
                              type="button"
                              onClick={() =>
                                setEducationDetailed((prev) => prev.filter((_, i) => i !== idx))
                              }
                              aria-label={`Remove education ${edu.school || edu.degree}`}
                              className="text-neutral-400 hover:text-[#D71921] transition"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* 04 // LinkedIn-Style Certifications & Licenses */}
                <div className="nothing-card p-6 space-y-4">
                  <div className="flex items-center justify-between">
                    <div className="font-mono text-xs uppercase tracking-[0.15em] text-neutral-400 inline-flex items-center gap-1.5">
                      <Award className="w-4 h-4" />
                      04 // CERTIFICATIONS &amp; LICENSES
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        setCertEditIdx(null);
                        setCertDraft(EMPTY_CERT);
                        setShowCertForm((v) => !v);
                      }}
                      className="nothing-btn-ghost px-3 py-1.5 text-[11px] inline-flex items-center gap-1"
                    >
                      <Plus className="w-3.5 h-3.5" />
                      Add Certification
                    </button>
                  </div>

                  {showCertForm && (
                    <div className="rounded-xl border border-[#2C2C30] bg-[#0A0A0A] p-4 space-y-3">
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                        <div className="sm:col-span-2">
                          <SingleAutocompleteInput
                            value={certDraft.name}
                            onChange={(val) => setCertDraft((d) => ({ ...d, name: val }))}
                            suggestions={CERTIFICATION_SUGGESTIONS}
                            placeholder="Certification Name (e.g. AWS Solutions Architect)"
                            className="px-3 py-2 text-xs"
                          />
                        </div>
                        <input
                          type="text"
                          value={certDraft.issuing_organization}
                          onChange={(e) =>
                            setCertDraft((d) => ({
                              ...d,
                              issuing_organization: e.target.value,
                            }))
                          }
                          placeholder="Issuing Organization (e.g. Amazon Web Services)"
                          className="nothing-input px-3 py-2 text-xs sm:col-span-2"
                        />
                        <input
                          type="text"
                          value={certDraft.issue_date}
                          onChange={(e) =>
                            setCertDraft((d) => ({ ...d, issue_date: e.target.value }))
                          }
                          placeholder="Issue Date (e.g. Jun 2024)"
                          className="nothing-input px-3 py-2 text-xs"
                        />
                        <input
                          type="text"
                          value={certDraft.expiration_date}
                          onChange={(e) =>
                            setCertDraft((d) => ({ ...d, expiration_date: e.target.value }))
                          }
                          placeholder="Expiration Date (optional)"
                          className="nothing-input px-3 py-2 text-xs"
                        />
                        <input
                          type="text"
                          value={certDraft.credential_id}
                          onChange={(e) =>
                            setCertDraft((d) => ({ ...d, credential_id: e.target.value }))
                          }
                          placeholder="Credential ID (optional)"
                          className="nothing-input px-3 py-2 text-xs"
                        />
                        <input
                          type="url"
                          value={certDraft.credential_url}
                          onChange={(e) =>
                            setCertDraft((d) => ({ ...d, credential_url: e.target.value }))
                          }
                          placeholder="Credential URL (optional)"
                          className="nothing-input px-3 py-2 text-xs"
                        />
                      </div>
                      <div className="flex justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            setShowCertForm(false);
                            setCertEditIdx(null);
                            setCertDraft(EMPTY_CERT);
                          }}
                          className="nothing-btn-ghost px-3 py-1.5 text-xs"
                        >
                          Cancel
                        </button>
                        <button
                          type="button"
                          onClick={saveCertDraft}
                          className="nothing-btn-primary px-4 py-1.5 text-xs"
                        >
                          {certEditIdx !== null ? "Update Certification" : "Save Certification"}
                        </button>
                      </div>
                    </div>
                  )}

                  {certificationsDetailed.length === 0 ? (
                    <div className="rounded-xl border border-dashed border-[#262626] p-4 text-xs text-neutral-500">
                      No certifications added yet. Click &ldquo;Add Certification&rdquo; to enter
                      issuing organization, dates, and credential ID/URL.
                    </div>
                  ) : (
                    <div className="space-y-2.5">
                      {certificationsDetailed.map((cert, idx) => (
                        <div
                          key={`${cert.name}-${idx}`}
                          className="rounded-xl border border-[#262626] bg-[#0A0A0A] px-4 py-3 flex items-start justify-between gap-3"
                        >
                          <div className="space-y-0.5 min-w-0">
                            <div className="text-sm font-semibold text-white">{cert.name}</div>
                            {cert.issuing_organization && (
                              <div className="text-xs text-neutral-300">
                                {cert.issuing_organization}
                              </div>
                            )}
                            {(cert.issue_date || cert.expiration_date || cert.credential_id) && (
                              <div className="font-mono text-[11px] text-neutral-500">
                                {[
                                  cert.issue_date ? `Issued ${cert.issue_date}` : "",
                                  cert.expiration_date ? `Expires ${cert.expiration_date}` : "",
                                  cert.credential_id ? `ID: ${cert.credential_id}` : "",
                                ]
                                  .filter(Boolean)
                                  .join(" // ")}
                              </div>
                            )}
                            {cert.credential_url && (
                              <a
                                href={cert.credential_url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 font-mono text-[11px] text-neutral-300 hover:text-white underline pt-0.5"
                              >
                                Show credential
                                <ExternalLink className="w-3 h-3" />
                              </a>
                            )}
                          </div>
                          <div className="flex items-center gap-2 shrink-0">
                            <button
                              type="button"
                              onClick={() => {
                                setCertDraft(cert);
                                setCertEditIdx(idx);
                                setShowCertForm(true);
                              }}
                              aria-label={`Edit certification ${cert.name}`}
                              className="text-neutral-400 hover:text-white transition"
                            >
                              <Pencil className="w-3.5 h-3.5" />
                            </button>
                            <button
                              type="button"
                              onClick={() =>
                                setCertificationsDetailed((prev) =>
                                  prev.filter((_, i) => i !== idx),
                                )
                              }
                              aria-label={`Remove certification ${cert.name}`}
                              className="text-neutral-400 hover:text-[#D71921] transition"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* 05 // Key Skills & Languages */}
                <div className="nothing-card p-6 space-y-4">
                  <div className="font-mono text-xs uppercase tracking-[0.15em] text-neutral-400">
                    05 // SKILLS &amp; LANGUAGES
                  </div>
                  <TagAutocompleteInput
                    id="profile-skills"
                    label="Key Skills"
                    values={skills}
                    onChange={setSkills}
                    suggestions={SKILL_SUGGESTIONS}
                    placeholder="Type a skill..."
                  />
                  <TagAutocompleteInput
                    id="profile-languages"
                    label="Languages"
                    values={languages}
                    onChange={setLanguages}
                    suggestions={LANGUAGE_SUGGESTIONS}
                    placeholder="Type a language..."
                  />
                </div>

                {/* 06 // Preferred Locations & Work Modes */}
                <div className="nothing-card p-6 space-y-4">
                  <div className="font-mono text-xs uppercase tracking-[0.15em] text-neutral-400">
                    06 // LOCATIONS &amp; WORK MODES
                  </div>
                  <TagAutocompleteInput
                    id="profile-cities"
                    label="Preferred Cities"
                    values={locations}
                    onChange={setLocations}
                    suggestions={CITY_SUGGESTIONS}
                    placeholder="Type a city..."
                  />
                  <div>
                    <label className="block font-mono text-[11px] uppercase text-neutral-400 mb-2">
                      Work Modes (Select one or more)
                    </label>
                    <div className="flex flex-wrap gap-2">
                      {WORK_MODE_CHOICES.map((m) => {
                        const active = workModes.includes(m.id);
                        return (
                          <button
                            key={m.id}
                            type="button"
                            aria-pressed={active}
                            onClick={() => setWorkModes((prev) => toggleItem(prev, m.id))}
                            className={`px-3 py-1.5 rounded-full font-mono text-xs border transition ${
                              active
                                ? "bg-white text-black border-white font-semibold"
                                : "bg-[#0A0A0A] text-neutral-300 border-[#2A2A2A] hover:border-neutral-500"
                            }`}
                          >
                            {active ? `✓ ${m.label}` : m.label}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                </div>
              </div>

              {/* Collapsible Advanced Settings (hidden by default; no Salary Currency field) */}
              <div className="nothing-card overflow-hidden">
                <button
                  type="button"
                  onClick={() => setShowAdvanced((v) => !v)}
                  aria-expanded={showAdvanced}
                  className="w-full px-6 py-4 flex items-center justify-between text-left hover:bg-[#161616] transition"
                >
                  <div>
                    <div className="font-mono text-xs uppercase tracking-[0.15em] text-neutral-300">
                      ADVANCED SETTINGS
                    </div>
                    <div className="text-xs text-neutral-500 mt-0.5">
                      Seniority tier, preferred countries, employment types, notice period, and
                      remote tech feeds
                    </div>
                  </div>
                  {showAdvanced ? (
                    <ChevronDown className="w-4 h-4 text-neutral-400" />
                  ) : (
                    <ChevronRight className="w-4 h-4 text-neutral-400" />
                  )}
                </button>

                {showAdvanced && (
                  <div className="px-6 pb-6 pt-2 border-t border-[#222222] space-y-4">
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                      <div>
                        <label className="block font-mono text-[11px] uppercase text-neutral-400 mb-1">
                          Seniority Tier
                        </label>
                        <select
                          value={seniorityTier}
                          onChange={(e) => setSeniorityTier(e.target.value)}
                          className="nothing-input w-full px-3 py-2 text-sm capitalize"
                        >
                          {SENIORITY_CHOICES.map((tier) => (
                            <option key={tier} value={tier} className="bg-black text-white">
                              {tier}
                            </option>
                          ))}
                        </select>
                      </div>

                      <div>
                        <label
                          htmlFor="preferred-country-select"
                          className="block font-mono text-[11px] uppercase text-neutral-400 mb-1"
                        >
                          Preferred Countries
                        </label>
                        <select
                          id="preferred-country-select"
                          value=""
                          onChange={(e) => {
                            const code = e.target.value;
                            if (code && !preferredCountries.includes(code)) {
                              setPreferredCountries((prev) => [...prev, code]);
                            }
                          }}
                          className="nothing-input w-full px-3 py-2 text-sm"
                        >
                          <option value="" className="bg-black text-white">
                            Select country to add...
                          </option>
                          {COUNTRY_OPTIONS.filter(
                            (opt) => !preferredCountries.includes(opt.code),
                          ).map((opt) => (
                            <option key={opt.code} value={opt.code} className="bg-black text-white">
                              {opt.label}
                            </option>
                          ))}
                        </select>
                      </div>

                      <div>
                        <label className="block font-mono text-[11px] uppercase text-neutral-400 mb-1">
                          Notice Period
                        </label>
                        <input
                          type="text"
                          value={noticePeriod}
                          onChange={(e) => setNoticePeriod(e.target.value)}
                          placeholder="e.g. Immediate / 30d"
                          className="nothing-input w-full px-3 py-2 text-sm"
                        />
                      </div>
                    </div>

                    {preferredCountries.length > 0 && (
                      <div className="flex flex-wrap gap-2">
                        {preferredCountries.map((code) => {
                          const match = COUNTRY_OPTIONS.find((c) => c.code === code);
                          return (
                            <span
                              key={code}
                              className="inline-flex items-center gap-1.5 rounded-full bg-[#1C1C1F] border border-[#343438] px-3 py-1 text-xs font-mono text-white"
                            >
                              {match ? match.label : code}
                              <button
                                type="button"
                                onClick={() =>
                                  setPreferredCountries((prev) => prev.filter((c) => c !== code))
                                }
                                aria-label={`Remove country ${code}`}
                                className="text-neutral-400 hover:text-[#D71921] transition"
                              >
                                <X className="w-3 h-3" />
                              </button>
                            </span>
                          );
                        })}
                      </div>
                    )}

                    <div>
                      <label className="block font-mono text-[11px] uppercase text-neutral-400 mb-2">
                        Employment Types
                      </label>
                      <div className="flex flex-wrap gap-2">
                        {EMPLOYMENT_CHOICES.map((emp) => {
                          const active = employmentTypes.includes(emp.id);
                          return (
                            <button
                              key={emp.id}
                              type="button"
                              onClick={() =>
                                setEmploymentTypes((prev) => toggleItem(prev, emp.id))
                              }
                              className={`px-3 py-1.5 rounded-full font-mono text-xs border transition ${
                                active
                                  ? "bg-white text-black border-white font-semibold"
                                  : "bg-[#0A0A0A] text-neutral-300 border-[#2A2A2A]"
                              }`}
                            >
                              {emp.label}
                            </button>
                          );
                        })}
                      </div>
                    </div>

                    <div className="flex items-center justify-between gap-3 rounded-xl border border-[#262626] bg-[#0A0A0A] px-4 py-3">
                      <div className="text-xs text-neutral-300">
                        Include Global Remote Tech Feeds (Remotive, Arbeitnow, RemoteOK)
                      </div>
                      <button
                        type="button"
                        onClick={() => setIncludeGlobalRemoteFeeds((prev) => !prev)}
                        className={`px-3.5 py-1 rounded-full font-mono text-xs font-semibold transition ${
                          includeGlobalRemoteFeeds
                            ? "bg-white text-black"
                            : "bg-[#D71921] text-white"
                        }`}
                      >
                        {includeGlobalRemoteFeeds ? "YES" : "NO"}
                      </button>
                    </div>
                  </div>
                )}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 nothing-card p-5">
                <div className="text-xs text-neutral-400">
                  Saving persists your profile; syncing keeps your default{" "}
                  <span className="font-mono text-white">Profile Search</span> preset ready for
                  one-click scans on the Jobs tab.
                </div>
                <div className="flex flex-wrap items-center gap-3">
                  <button
                    type="button"
                    disabled={saveProfileMutation.isPending}
                    onClick={() => saveProfileMutation.mutate()}
                    className="nothing-btn-ghost px-5 py-2.5 inline-flex items-center gap-2 disabled:opacity-50"
                  >
                    <CheckCircle2 className="w-4 h-4" />
                    {saveProfileMutation.isPending ? "SAVING..." : "Save Profile"}
                  </button>
                  <button
                    type="button"
                    disabled={saveAndSyncMutation.isPending}
                    onClick={() => saveAndSyncMutation.mutate()}
                    className="nothing-btn-primary px-5 py-2.5 inline-flex items-center gap-2 disabled:opacity-50"
                  >
                    <Sparkles className="w-4 h-4" />
                    {saveAndSyncMutation.isPending
                      ? "SYNCING..."
                      : "Save Profile & Sync Job Search"}
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
