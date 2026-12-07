import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BellPlus,
  BookmarkPlus,
  ExternalLink,
  Plus,
  RefreshCw,
  RotateCcw,
  Search,
  Shield,
  SlidersHorizontal,
  Sparkles,
  Trash2,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { JobFeedItem, SalaryEstimateResponse } from "../api/types";
import {
  SingleAutocompleteInput,
  TagAutocompleteInput,
} from "../components/TagAutocompleteInput";
import {
  CERTIFICATION_SUGGESTIONS,
  CITY_SUGGESTIONS,
  ROLE_TITLE_SUGGESTIONS,
  SKILL_SUGGESTIONS,
} from "../data/suggestions";

type VerdictTab = "all" | "strong_match" | "stretch" | "reject" | "unevaluated";
type DatePostedFilter = "any" | "24h" | "week" | "month";

const DOMAIN_OPTIONS = [
  { value: "all", label: "All Domains" },
  { value: "tech", label: "Tech & Engineering" },
  { value: "finance_ops", label: "Finance & Ops" },
  { value: "human_resources", label: "Human Resources" },
  { value: "healthcare", label: "Healthcare" },
  { value: "education_academia", label: "Education / Academia" },
  { value: "general", label: "General" },
];

export function FeedPage() {
  const queryClient = useQueryClient();
  const [presetId, setPresetId] = useState<string>("");
  const [verdict, setVerdict] = useState<VerdictTab>("all");
  const [domain, setDomain] = useState<string>("all");
  const [workModes, setWorkModes] = useState<string[]>([]);
  const [datePosted, setDatePosted] = useState<DatePostedFilter>("any");
  const [seniority, setSeniority] = useState<string>("");
  const [employmentType, setEmploymentType] = useState<string>("");
  const [minSalary, setMinSalary] = useState<string>("");
  const [directOnly, setDirectOnly] = useState<boolean>(false);
  const [city, setCity] = useState<string>("");
  const [search, setSearch] = useState<string>("");
  const [sort, setSort] = useState<"relevance" | "ats_score" | "salary" | "newest">("relevance");
  const [page, setPage] = useState<number>(1);
  const [selectedJob, setSelectedJob] = useState<JobFeedItem | null>(null);
  const [salaryLookup, setSalaryLookup] = useState<Record<string, SalaryEstimateResponse>>({});
  const [banner, setBanner] = useState<string>("");
  const [showFiltersDrawer, setShowFiltersDrawer] = useState<boolean>(false);

  // Inline custom preset creation & alert scheduling state
  const [newPresetName, setNewPresetName] = useState("");
  const [newTitles, setNewTitles] = useState<string[]>([]);
  const [newCities, setNewCities] = useState<string[]>([]);
  const [newMustHave, setNewMustHave] = useState<string[]>([]);
  const [newMinSalary, setNewMinSalary] = useState("");
  const [newDirectOnly, setNewDirectOnly] = useState(true);
  const [newUseLlm, setNewUseLlm] = useState(true);
  const [newIncludeRemoteFeeds, setNewIncludeRemoteFeeds] = useState(true);
  const [alertCron, setAlertCron] = useState("0 9 * * *");

  const profileQuery = useQuery({
    queryKey: ["profile", "active"],
    queryFn: api.getActiveProfile,
    retry: false,
  });

  const presetsQuery = useQuery({
    queryKey: ["presets"],
    queryFn: api.listPresets,
  });

  useEffect(() => {
    const items = presetsQuery.data?.items ?? [];
    if (!presetId && items.length > 0) {
      const def = items.find((p) => p.is_default) ?? items[0];
      setPresetId(def.id);
    }
  }, [presetsQuery.data, presetId]);

  useEffect(() => {
    if (!selectedJob) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setSelectedJob(null);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [selectedJob]);

  const feedQuery = useQuery({
    queryKey: [
      "jobs",
      {
        presetId,
        verdict,
        domain,
        workModes,
        datePosted,
        seniority,
        employmentType,
        minSalary,
        directOnly,
        city,
        search,
        sort,
        page,
      },
    ],
    queryFn: () =>
      api.listJobs({
        preset_id: presetId || undefined,
        verdict,
        domain,
        work_mode: workModes.length > 0 ? workModes.join(",") : undefined,
        date_posted: datePosted !== "any" ? datePosted : undefined,
        seniority: seniority || undefined,
        employment_type: employmentType || undefined,
        min_salary: minSalary ? Number(minSalary) : undefined,
        direct_only: directOnly ? true : undefined,
        city: city || undefined,
        search: search || undefined,
        sort,
        page,
        page_size: 20,
      }),
  });

  const scanMutation = useMutation({
    mutationFn: () =>
      api.scanJobs({
        preset_id: presetId || null,
        keywords: search,
        location: city,
      }),
    onSuccess: (res) => {
      if (res.preset_id && !presetId) {
        setPresetId(res.preset_id);
      }
      setBanner(res.message);
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
      void queryClient.invalidateQueries({ queryKey: ["presets"] });
      void queryClient.invalidateQueries({ queryKey: ["usage"] });
    },
    onError: (err: Error) => setBanner(err.message),
  });

  const createPresetMutation = useMutation({
    mutationFn: () =>
      api.createPreset({
        name: newPresetName.trim(),
        is_default: true,
        filters: {
          domains: domain ? [domain] : ["all"],
          target_titles: newTitles,
          excluded_titles: [],
          allowed_work_modes:
            workModes.length > 0 ? workModes : ["onsite", "hybrid", "remote"],
          allowed_countries: [],
          allowed_cities: newCities,
          employment_types: [],
          min_salary: newMinSalary ? Number(newMinSalary) : null,
          salary_currency: "INR",
          undisclosed_salary_policy: "allow",
          must_have_keywords: newMustHave,
          nice_to_have_keywords: [],
          excluded_keywords: [],
          included_companies: [],
          excluded_companies: [],
          include_global_remote_feeds: newIncludeRemoteFeeds,
          allowed_providers: [],
          excluded_providers: [],
          direct_only: newDirectOnly,
          freshness_days: 30,
          strong_match_threshold: 80,
          use_llm_judge: newUseLlm,
        },
      }),
    onSuccess: (created) => {
      setPresetId(created.id);
      setNewPresetName("");
      setBanner(`Preset "${created.name}" saved & activated.`);
      void queryClient.invalidateQueries({ queryKey: ["presets"] });
    },
    onError: (err: Error) => setBanner(err.message),
  });

  const deletePresetMutation = useMutation({
    mutationFn: api.deletePreset,
    onSuccess: () => {
      setPresetId("");
      void queryClient.invalidateQueries({ queryKey: ["presets"] });
    },
  });

  const scheduleAlertMutation = useMutation({
    mutationFn: () => {
      if (!presetId) throw new Error("Save or select a search preset first.");
      return api.createSchedule({ preset_id: presetId, cron_expr: alertCron });
    },
    onSuccess: () => {
      setBanner("Recurring alert schedule saved in Tracker -> Alerts.");
      void queryClient.invalidateQueries({ queryKey: ["alerts"] });
    },
    onError: (err: Error) => setBanner(err.message),
  });

  const saveMutation = useMutation({
    mutationFn: (job: JobFeedItem) =>
      api.createApplication({
        canonical_job_id: job.id,
        evaluation_id: job.evaluation?.id ?? null,
        status: "saved",
      }),
    onSuccess: () => {
      setBanner("Saved job to Application Tracker.");
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
    },
    onError: (err: Error) => setBanner(err.message),
  });

  async function handleSalaryCheck(job: JobFeedItem) {
    const est = await api.getSalaryEstimate(
      job.title,
      job.country ? job.country.toLowerCase() : "in",
      job.city || job.location,
    );
    setSalaryLookup((prev) => ({ ...prev, [job.id]: est }));
  }

  function resetLinkedInFilters() {
    setDomain("all");
    setWorkModes([]);
    setDatePosted("any");
    setSeniority("");
    setEmploymentType("");
    setMinSalary("");
    setDirectOnly(false);
    setCity("");
    setSearch("");
    setSort("relevance");
    setPage(1);
  }

  const hasActiveFilters =
    domain !== "all" ||
    workModes.length > 0 ||
    datePosted !== "any" ||
    seniority !== "" ||
    employmentType !== "" ||
    minSalary !== "" ||
    directOnly ||
    city.trim() !== "" ||
    search.trim() !== "";

  const counts = feedQuery.data?.counts_by_verdict ?? {
    strong_match: 0,
    stretch: 0,
    reject: 0,
    unevaluated: 0,
  };
  const items = feedQuery.data?.items ?? [];
  const hasProfile = Boolean(profileQuery.data?.id);
  const selectedSalaryEst = selectedJob ? salaryLookup[selectedJob.id] : undefined;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="font-mono text-[11px] uppercase tracking-[0.2em] text-neutral-500">
            01 // PRECISION JOB SCANNER
          </div>
          <h1 className="font-ndot text-3xl text-white tracking-wider mt-1">JOBS</h1>
          <p className="text-sm text-neutral-400 mt-1">
            One-click scan across configured India &amp; global remote sources ranked against your
            Profile.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Active Search Preset"
            value={presetId}
            onChange={(e) => {
              setPresetId(e.target.value);
              setPage(1);
            }}
            className="nothing-input px-3.5 py-2 text-sm"
          >
            <option value="" className="bg-black text-white">
              Auto (Active Profile)
            </option>
            {(presetsQuery.data?.items ?? []).map((p) => (
              <option key={p.id} value={p.id} className="bg-black text-white">
                {p.name}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => setShowFiltersDrawer((v) => !v)}
            className="nothing-btn-ghost inline-flex items-center gap-1.5 px-4 py-2.5"
          >
            <SlidersHorizontal className="w-3.5 h-3.5" />
            Search Filters &amp; Presets
          </button>

          <button
            type="button"
            disabled={scanMutation.isPending}
            onClick={() => scanMutation.mutate()}
            className="nothing-btn-red inline-flex items-center gap-1.5 px-5 py-2.5 disabled:opacity-50"
          >
            <Sparkles className="w-3.5 h-3.5" />
            {scanMutation.isPending ? "SCANNING..." : "Scan & Match Jobs"}
          </button>
        </div>
      </div>

      {/* Guided onboarding stepper when user has not uploaded a resume yet */}
      {!profileQuery.isLoading && !hasProfile && (
        <div className="nothing-card p-5 border-[#D71921]/50 flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="font-mono text-xs uppercase tracking-wider text-[#D71921]">
              STEP 1 // UPLOAD YOUR RESUME FIRST
            </div>
            <p className="text-sm text-neutral-300">
              Upload your resume in <span className="font-semibold text-white">Profile</span> so
              JobRadar extracts your exact skills, credentials, and preferences automatically.
            </p>
          </div>
          <Link to="/profile" className="nothing-btn-primary px-5 py-2.5 inline-flex items-center">
            Go to Profile
          </Link>
        </div>
      )}

      {banner && (
        <div className="rounded-xl border border-neutral-700 bg-[#141414] px-4 py-2.5 font-mono text-xs text-white flex items-center gap-2">
          <span className="w-2 h-2 rounded-full bg-[#D71921] inline-block shrink-0" />
          {banner}
        </div>
      )}

      {/* Search & LinkedIn-Style Filter Strip */}
      <div className="nothing-card p-4 space-y-3">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <div className="relative lg:col-span-2">
            <Search className="w-4 h-4 text-neutral-500 absolute left-3 top-3 z-10 pointer-events-none" />
            <SingleAutocompleteInput
              value={search}
              onChange={(val) => {
                setSearch(val);
                setPage(1);
              }}
              suggestions={[...ROLE_TITLE_SUGGESTIONS, ...SKILL_SUGGESTIONS]}
              placeholder="Search title, skill, or company..."
              className="pl-9 pr-3 py-2 text-sm"
            />
          </div>
          <SingleAutocompleteInput
            value={city}
            onChange={(val) => {
              setCity(val);
              setPage(1);
            }}
            suggestions={CITY_SUGGESTIONS}
            placeholder="Location / City..."
            className="px-3 py-2 text-sm"
          />
          <select
            aria-label="Sort Jobs"
            value={sort}
            onChange={(e) => setSort(e.target.value as typeof sort)}
            className="nothing-input px-3 py-2 text-sm"
          >
            <option value="relevance" className="bg-black text-white">
              Sort: Relevance
            </option>
            <option value="ats_score" className="bg-black text-white">
              Sort: ATS Score
            </option>
            <option value="salary" className="bg-black text-white">
              Sort: Salary
            </option>
            <option value="newest" className="bg-black text-white">
              Sort: Most Recent
            </option>
          </select>
        </div>

        {/* LinkedIn-style Facet Pills */}
        <div className="flex flex-wrap items-center gap-2 pt-1">
          <select
            aria-label="Date Posted"
            value={datePosted}
            onChange={(e) => {
              setDatePosted(e.target.value as DatePostedFilter);
              setPage(1);
            }}
            className={`rounded-full px-3.5 py-1.5 font-mono text-xs border transition ${
              datePosted !== "any"
                ? "bg-white text-black border-white font-semibold"
                : "bg-[#0A0A0A] text-neutral-300 border-[#2A2A2A]"
            }`}
          >
            <option value="any" className="bg-black text-white">
              Date Posted: Any
            </option>
            <option value="24h" className="bg-black text-white">
              Past 24 hours
            </option>
            <option value="week" className="bg-black text-white">
              Past week
            </option>
            <option value="month" className="bg-black text-white">
              Past month
            </option>
          </select>

          <select
            aria-label="Experience Level"
            value={seniority}
            onChange={(e) => {
              setSeniority(e.target.value);
              setPage(1);
            }}
            className={`rounded-full px-3.5 py-1.5 font-mono text-xs border transition ${
              seniority
                ? "bg-white text-black border-white font-semibold"
                : "bg-[#0A0A0A] text-neutral-300 border-[#2A2A2A]"
            }`}
          >
            <option value="" className="bg-black text-white">
              Experience Level
            </option>
            <option value="intern" className="bg-black text-white">
              Internship
            </option>
            <option value="junior" className="bg-black text-white">
              Entry / Junior
            </option>
            <option value="mid" className="bg-black text-white">
              Associate / Mid
            </option>
            <option value="senior" className="bg-black text-white">
              Mid-Senior / Senior
            </option>
            <option value="lead" className="bg-black text-white">
              Lead / Manager
            </option>
            <option value="principal" className="bg-black text-white">
              Principal / Director
            </option>
          </select>

          <select
            aria-label="Job Type"
            value={employmentType}
            onChange={(e) => {
              setEmploymentType(e.target.value);
              setPage(1);
            }}
            className={`rounded-full px-3.5 py-1.5 font-mono text-xs border transition ${
              employmentType
                ? "bg-white text-black border-white font-semibold"
                : "bg-[#0A0A0A] text-neutral-300 border-[#2A2A2A]"
            }`}
          >
            <option value="" className="bg-black text-white">
              Job Type
            </option>
            <option value="full_time" className="bg-black text-white">
              Full-Time
            </option>
            <option value="part_time" className="bg-black text-white">
              Part-Time
            </option>
            <option value="contract" className="bg-black text-white">
              Contract
            </option>
            <option value="internship" className="bg-black text-white">
              Internship
            </option>
          </select>

          <div
            role="group"
            aria-label="Work Mode Filter"
            className="inline-flex flex-wrap items-center gap-1.5"
          >
            {(
              [
                ["onsite", "On-site"],
                ["hybrid", "Hybrid"],
                ["remote", "Remote"],
              ] as const
            ).map(([modeKey, modeLabel]) => {
              const active = workModes.includes(modeKey);
              return (
                <button
                  key={modeKey}
                  type="button"
                  aria-pressed={active}
                  onClick={() => {
                    setWorkModes((prev) =>
                      prev.includes(modeKey) ? prev.filter((m) => m !== modeKey) : [...prev, modeKey],
                    );
                    setPage(1);
                  }}
                  className={`rounded-full px-3 py-1.5 font-mono text-xs border transition ${
                    active
                      ? "bg-white text-black border-white font-semibold"
                      : "bg-[#0A0A0A] text-neutral-300 border-[#2A2A2A] hover:border-neutral-500"
                  }`}
                >
                  {modeLabel}
                </button>
              );
            })}
          </div>

          <select
            aria-label="Domain"
            value={domain}
            onChange={(e) => {
              setDomain(e.target.value);
              setPage(1);
            }}
            className={`rounded-full px-3.5 py-1.5 font-mono text-xs border transition ${
              domain !== "all"
                ? "bg-white text-black border-white font-semibold"
                : "bg-[#0A0A0A] text-neutral-300 border-[#2A2A2A]"
            }`}
          >
            {DOMAIN_OPTIONS.map((d) => (
              <option key={d.value} value={d.value} className="bg-black text-white">
                {d.label}
              </option>
            ))}
          </select>

          <select
            aria-label="Minimum Salary"
            value={minSalary}
            onChange={(e) => {
              setMinSalary(e.target.value);
              setPage(1);
            }}
            className={`rounded-full px-3.5 py-1.5 font-mono text-xs border transition ${
              minSalary
                ? "bg-white text-black border-white font-semibold"
                : "bg-[#0A0A0A] text-neutral-300 border-[#2A2A2A]"
            }`}
          >
            <option value="" className="bg-black text-white">
              Salary: Any
            </option>
            <option value="300000" className="bg-black text-white">
              3,00,000+
            </option>
            <option value="600000" className="bg-black text-white">
              6,00,000+
            </option>
            <option value="1000000" className="bg-black text-white">
              10,00,000+
            </option>
            <option value="1500000" className="bg-black text-white">
              15,00,000+
            </option>
            <option value="2500000" className="bg-black text-white">
              25,00,000+
            </option>
          </select>

          <button
            type="button"
            onClick={() => {
              setDirectOnly((v) => !v);
              setPage(1);
            }}
            className={`rounded-full px-3.5 py-1.5 font-mono text-xs border transition ${
              directOnly
                ? "bg-white text-black border-white font-semibold"
                : "bg-[#0A0A0A] text-neutral-300 border-[#2A2A2A] hover:border-neutral-500"
            }`}
          >
            Direct Employers Only
          </button>

          {hasActiveFilters && (
            <button
              type="button"
              onClick={resetLinkedInFilters}
              className="rounded-full px-3 py-1.5 font-mono text-xs text-neutral-400 hover:text-white inline-flex items-center gap-1 transition"
            >
              <RotateCcw className="w-3 h-3" />
              Reset
            </button>
          )}
        </div>
      </div>

      {/* Inline Collapsible Search Filters, Saved Presets & Alert Toggle */}
      {showFiltersDrawer && (
        <div className="nothing-card p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="font-mono text-xs uppercase tracking-[0.15em] text-neutral-300">
              CUSTOM SEARCH PRESET &amp; ALERT BUILDER
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Alert Frequency"
                value={alertCron}
                onChange={(e) => setAlertCron(e.target.value)}
                className="nothing-input px-3 py-1.5 text-xs font-mono"
              >
                <option value="0 9 * * *" className="bg-black text-white">
                  Daily at 9:00 AM
                </option>
                <option value="0 9,18 * * *" className="bg-black text-white">
                  Twice Daily (9 AM &amp; 6 PM)
                </option>
                <option value="0 9 * * 1" className="bg-black text-white">
                  Weekly (Monday 9 AM)
                </option>
              </select>
              <button
                type="button"
                disabled={!presetId || scheduleAlertMutation.isPending}
                onClick={() => scheduleAlertMutation.mutate()}
                className="nothing-btn-ghost inline-flex items-center gap-1.5 px-3.5 py-1.5 disabled:opacity-50"
              >
                <BellPlus className="w-3.5 h-3.5" />
                Enable Job Alert
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="space-y-3">
              <input
                type="text"
                placeholder="Preset Name (e.g. Bengaluru Backend Roles)"
                value={newPresetName}
                onChange={(e) => setNewPresetName(e.target.value)}
                className="nothing-input w-full px-3.5 py-2 text-sm"
              />
              <TagAutocompleteInput
                label="Target Job Titles"
                values={newTitles}
                onChange={setNewTitles}
                suggestions={ROLE_TITLE_SUGGESTIONS}
                placeholder="Type job title..."
              />
              <TagAutocompleteInput
                label="Allowed Cities"
                values={newCities}
                onChange={setNewCities}
                suggestions={CITY_SUGGESTIONS}
                placeholder="Type city..."
              />
            </div>

            <div className="space-y-3">
              <TagAutocompleteInput
                label="Must-Have Skills / Certifications"
                values={newMustHave}
                onChange={setNewMustHave}
                suggestions={[...CERTIFICATION_SUGGESTIONS, ...SKILL_SUGGESTIONS]}
                placeholder="Type required skill or certification..."
              />
              <input
                type="number"
                placeholder="Minimum Annual Salary (optional)"
                value={newMinSalary}
                onChange={(e) => setNewMinSalary(e.target.value)}
                className="nothing-input w-full px-3.5 py-2 text-sm"
              />
              <div className="flex flex-wrap gap-4 font-mono text-xs text-neutral-300 pt-1">
                <label className="inline-flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={newDirectOnly}
                    onChange={(e) => setNewDirectOnly(e.target.checked)}
                    className="accent-[#D71921]"
                  />
                  Direct Employers Only
                </label>
                <label className="inline-flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={newUseLlm}
                    onChange={(e) => setNewUseLlm(e.target.checked)}
                    className="accent-[#D71921]"
                  />
                  Free LLM Judge
                </label>
                <label className="inline-flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={newIncludeRemoteFeeds}
                    onChange={(e) => setNewIncludeRemoteFeeds(e.target.checked)}
                    className="accent-[#D71921]"
                  />
                  Global Remote Tech Feeds: {newIncludeRemoteFeeds ? "Yes" : "No"}
                </label>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <button
              type="button"
              disabled={!newPresetName.trim() || createPresetMutation.isPending}
              onClick={() => createPresetMutation.mutate()}
              className="nothing-btn-primary inline-flex items-center gap-1.5 px-5 py-2 disabled:opacity-50"
            >
              <Plus className="w-3.5 h-3.5" />
              Save Preset
            </button>

            <div className="flex flex-wrap gap-2">
              {(presetsQuery.data?.items ?? []).map((p) => (
                <div
                  key={p.id}
                  className="inline-flex items-center gap-2 rounded-full border border-[#2A2A2A] bg-[#0A0A0A] px-3 py-1 text-xs font-mono text-neutral-300"
                >
                  <button
                    type="button"
                    onClick={() => setPresetId(p.id)}
                    className={p.id === presetId ? "text-white font-semibold" : "hover:text-white"}
                  >
                    {p.name}
                  </button>
                  <button
                    type="button"
                    onClick={() => deletePresetMutation.mutate(p.id)}
                    className="text-neutral-500 hover:text-[#D71921]"
                    aria-label={`Delete preset ${p.name}`}
                  >
                    <Trash2 className="w-3 h-3" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        {(
          [
            ["all", "All Jobs", counts.strong_match + counts.stretch + counts.reject + counts.unevaluated],
            ["strong_match", "Strong Match", counts.strong_match],
            ["stretch", "Stretch", counts.stretch],
            ["reject", "Rejected (Audit)", counts.reject],
            ["unevaluated", "Unevaluated", counts.unevaluated],
          ] as const
        ).map(([tabKey, label, count]) => (
          <button
            key={tabKey}
            type="button"
            onClick={() => {
              setVerdict(tabKey);
              setPage(1);
            }}
            className={`px-3.5 py-1.5 rounded-full font-mono text-xs uppercase tracking-wider border transition ${
              verdict === tabKey
                ? "bg-white text-black border-white font-semibold"
                : "bg-[#111111] text-neutral-300 border-[#262626] hover:border-neutral-500"
            }`}
          >
            {label} ({count})
          </button>
        ))}
      </div>

      {feedQuery.isLoading ? (
        <div className="nothing-card p-8 text-center font-mono text-xs uppercase text-neutral-500">
          LOADING JOB FEED...
        </div>
      ) : items.length === 0 ? (
        <div className="nothing-card p-8 text-center space-y-2">
          <div className="font-ndot text-xl text-white">NO JOBS MATCH THIS VIEW</div>
          <p className="text-sm text-neutral-400">
            Click <span className="text-white font-semibold">Scan &amp; Match Jobs</span> above or
            inspect Stretch/Rejected tabs.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {items.map((job) => {
            const salEst = salaryLookup[job.id];
            return (
              <div
                key={job.id}
                role="button"
                tabIndex={0}
                onClick={() => setSelectedJob(job)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    setSelectedJob(job);
                  }
                }}
                className="nothing-card p-5 hover:border-neutral-400 transition space-y-3 cursor-pointer text-left"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="text-lg font-semibold text-white group-hover:text-[#D71921]">
                      {job.title}
                    </div>
                    <div className="font-mono text-xs text-neutral-400 mt-1">
                      {job.company} // {job.location || job.city || "Unspecified"} //{" "}
                      <span className="uppercase">{job.work_mode}</span>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="px-2.5 py-1 rounded-full bg-[#1A1A1D] border border-[#2C2C30] font-mono text-[11px] text-neutral-300">
                      {job.domain_category}
                    </span>
                    <span
                      title={
                        job.trust_flags.length > 0
                          ? `Flags: ${job.trust_flags.join(", ")}`
                          : "Trust score"
                      }
                      className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full font-mono text-[11px] font-medium border ${
                        job.trust_score === null
                          ? "bg-[#1A1A1D] border-[#2C2C30] text-neutral-400"
                          : job.trust_score >= 80
                            ? "bg-emerald-950/60 border-emerald-700/60 text-emerald-300"
                            : job.trust_score >= 50
                              ? "bg-amber-950/60 border-amber-700/60 text-amber-300"
                              : "bg-[#D71921]/20 border-[#D71921] text-red-200"
                      }`}
                    >
                      <Shield className="w-3 h-3" />
                      {job.trust_score === null
                        ? "Unverified"
                        : job.trust_score >= 80
                          ? `Trust ${Math.round(job.trust_score)}%`
                          : job.trust_score >= 50
                            ? `Caution ${Math.round(job.trust_score)}%`
                            : `Scam Risk ${Math.round(job.trust_score)}%`}
                    </span>
                    {job.evaluation && (
                      <span
                        className={`px-2.5 py-1 rounded-full font-mono text-[11px] font-semibold border ${
                          job.evaluation.verdict === "strong_match"
                            ? "bg-white text-black border-white"
                            : job.evaluation.verdict === "stretch"
                              ? "bg-amber-950/60 border-amber-700/60 text-amber-300"
                              : "bg-[#D71921]/20 border-[#D71921] text-red-200"
                        }`}
                      >
                        REL {job.evaluation.relevance_score}% // ATS {job.evaluation.ats_score}%
                      </span>
                    )}
                  </div>
                </div>

                <p className="text-sm text-neutral-400 line-clamp-2">{job.description_text}</p>

                <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                  <div className="flex flex-wrap items-center gap-2 font-mono text-xs text-neutral-400">
                    {job.salary_min || job.salary_max ? (
                      <span className="text-emerald-300 bg-emerald-950/60 border border-emerald-800/60 px-2.5 py-1 rounded-full">
                        {job.salary_currency ?? ""} {job.salary_min?.toLocaleString() ?? "?"} -{" "}
                        {job.salary_max?.toLocaleString() ?? "?"}
                      </span>
                    ) : salEst ? (
                      <span className="text-white bg-[#1A1A1D] border border-[#333333] px-2.5 py-1 rounded-full">
                        Est ({salEst.source}): {salEst.currency}{" "}
                        {salEst.salary_median?.toLocaleString() ?? "N/A"}
                      </span>
                    ) : (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          void handleSalaryCheck(job);
                        }}
                        className="nothing-btn-ghost inline-flex items-center gap-1 px-3 py-1"
                      >
                        <RefreshCw className="w-3 h-3" />
                        Estimate Salary (Adzuna)
                      </button>
                    )}
                    {job.source_urls.map((src, idx) => (
                      <a
                        key={`${src.provider}-${idx}`}
                        href={src.url}
                        target="_blank"
                        rel="noreferrer"
                        onClick={(e) => e.stopPropagation()}
                        className="inline-flex items-center gap-1 text-neutral-300 hover:text-white underline"
                      >
                        {src.provider}
                        <ExternalLink className="w-3 h-3" />
                      </a>
                    ))}
                  </div>

                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedJob(job);
                      }}
                      className="nothing-btn-ghost px-3.5 py-1.5"
                    >
                      Inspect
                    </button>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        saveMutation.mutate(job);
                      }}
                      className="nothing-btn-primary inline-flex items-center gap-1 px-3.5 py-1.5"
                    >
                      <BookmarkPlus className="w-3.5 h-3.5" />
                      Save to Tracker
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {feedQuery.data?.has_more && (
        <div className="flex justify-center">
          <button
            type="button"
            onClick={() => setPage((p) => p + 1)}
            className="nothing-btn-ghost px-5 py-2"
          >
            Load Next Page
          </button>
        </div>
      )}

      {/* Opened Job Detail Drawer with ALL preview card actions & badges */}
      {selectedJob && (
        <div
          className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex justify-end"
          onClick={() => setSelectedJob(null)}
        >
          <div
            role="dialog"
            aria-label={selectedJob.title}
            onClick={(e) => e.stopPropagation()}
            className="bg-[#0F0F10] border-l border-[#262626] w-full max-w-2xl h-full overflow-y-auto p-6 space-y-5 shadow-2xl"
          >
            <div className="flex items-start justify-between gap-4">
              <div>
                <h2 className="text-xl font-bold text-white">{selectedJob.title}</h2>
                <p className="font-mono text-xs text-neutral-400 mt-1">
                  {selectedJob.company} // {selectedJob.location || selectedJob.city || "Remote"} //{" "}
                  <span className="uppercase">{selectedJob.work_mode}</span>
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedJob(null)}
                className="nothing-btn-ghost px-3 py-1"
              >
                Close
              </button>
            </div>

            {/* Preview Card Metadata Badges */}
            <div className="flex flex-wrap items-center gap-2">
              <span className="px-2.5 py-1 rounded-full bg-[#1A1A1D] border border-[#2C2C30] font-mono text-[11px] text-neutral-300">
                {selectedJob.domain_category}
              </span>
              {selectedJob.employment_type && (
                <span className="px-2.5 py-1 rounded-full bg-[#1A1A1D] border border-[#2C2C30] font-mono text-[11px] text-neutral-300 uppercase">
                  {selectedJob.employment_type.replace("_", " ")}
                </span>
              )}
              {selectedJob.seniority && selectedJob.seniority !== "unspecified" && (
                <span className="px-2.5 py-1 rounded-full bg-[#1A1A1D] border border-[#2C2C30] font-mono text-[11px] text-neutral-300 uppercase">
                  {selectedJob.seniority}
                </span>
              )}
              <span
                className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full font-mono text-[11px] font-medium border ${
                  selectedJob.trust_score === null
                    ? "bg-[#1A1A1D] border-[#2C2C30] text-neutral-400"
                    : selectedJob.trust_score >= 80
                      ? "bg-emerald-950/60 border-emerald-700/60 text-emerald-300"
                      : selectedJob.trust_score >= 50
                        ? "bg-amber-950/60 border-amber-700/60 text-amber-300"
                        : "bg-[#D71921]/20 border-[#D71921] text-red-200"
                }`}
              >
                <Shield className="w-3 h-3" />
                {selectedJob.trust_score === null
                  ? "Unverified"
                  : selectedJob.trust_score >= 80
                    ? `Trust ${Math.round(selectedJob.trust_score)}%`
                    : selectedJob.trust_score >= 50
                      ? `Caution ${Math.round(selectedJob.trust_score)}%`
                      : `Scam Risk ${Math.round(selectedJob.trust_score)}%`}
              </span>
              {selectedJob.evaluation && (
                <span
                  className={`px-2.5 py-1 rounded-full font-mono text-[11px] font-semibold border ${
                    selectedJob.evaluation.verdict === "strong_match"
                      ? "bg-white text-black border-white"
                      : selectedJob.evaluation.verdict === "stretch"
                        ? "bg-amber-950/60 border-amber-700/60 text-amber-300"
                        : "bg-[#D71921]/20 border-[#D71921] text-red-200"
                  }`}
                >
                  REL {selectedJob.evaluation.relevance_score}% // ATS{" "}
                  {selectedJob.evaluation.ats_score}%
                </span>
              )}
            </div>

            {/* Preview Card Action Bar mirrored inside Detail Drawer */}
            <div className="rounded-xl border border-[#262626] bg-[#141416] p-4 flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2 font-mono text-xs text-neutral-300">
                {selectedJob.salary_min || selectedJob.salary_max ? (
                  <span className="text-emerald-300 bg-emerald-950/60 border border-emerald-800/60 px-2.5 py-1 rounded-full">
                    {selectedJob.salary_currency ?? ""}{" "}
                    {selectedJob.salary_min?.toLocaleString() ?? "?"} -{" "}
                    {selectedJob.salary_max?.toLocaleString() ?? "?"}
                  </span>
                ) : selectedSalaryEst ? (
                  <span className="text-white bg-[#1A1A1D] border border-[#333333] px-2.5 py-1 rounded-full">
                    Est ({selectedSalaryEst.source}): {selectedSalaryEst.currency}{" "}
                    {selectedSalaryEst.salary_median?.toLocaleString() ?? "N/A"}
                  </span>
                ) : (
                  <button
                    type="button"
                    onClick={() => void handleSalaryCheck(selectedJob)}
                    className="nothing-btn-ghost inline-flex items-center gap-1 px-3 py-1.5"
                  >
                    <RefreshCw className="w-3 h-3" />
                    Estimate Salary (Adzuna)
                  </button>
                )}

                {selectedJob.source_urls.length > 0 ? (
                  selectedJob.source_urls.map((src, idx) => (
                    <a
                      key={`drawer-${src.provider}-${idx}`}
                      href={src.url}
                      target="_blank"
                      rel="noreferrer"
                      className="nothing-btn-ghost inline-flex items-center gap-1 px-3 py-1.5"
                    >
                      Apply ({src.provider})
                      <ExternalLink className="w-3 h-3" />
                    </a>
                  ))
                ) : (
                  <a
                    href={selectedJob.canonical_url}
                    target="_blank"
                    rel="noreferrer"
                    className="nothing-btn-ghost inline-flex items-center gap-1 px-3 py-1.5"
                  >
                    Open Original Posting
                    <ExternalLink className="w-3 h-3" />
                  </a>
                )}
              </div>

              <button
                type="button"
                onClick={() => saveMutation.mutate(selectedJob)}
                className="nothing-btn-primary inline-flex items-center gap-1.5 px-4 py-2"
              >
                <BookmarkPlus className="w-3.5 h-3.5" />
                Save to Tracker
              </button>
            </div>

            {selectedJob.trust_flags.length > 0 && (
              <div className="rounded-xl border border-[#D71921] bg-[#D71921]/10 p-4 space-y-1 font-mono text-xs text-red-200">
                <div className="font-semibold">
                  Trust Risk Flags ({Math.round(selectedJob.trust_score ?? 0)}%)
                </div>
                <div>{selectedJob.trust_flags.join(", ")}</div>
              </div>
            )}

            {selectedJob.evaluation && (
              <div className="rounded-xl border border-[#262626] p-4 space-y-3 bg-[#151517]">
                <div className="font-mono text-xs uppercase text-white">
                  Verdict: {selectedJob.evaluation.verdict} (Rel{" "}
                  {selectedJob.evaluation.relevance_score}% // ATS{" "}
                  {selectedJob.evaluation.ats_score}%)
                </div>
                {selectedJob.evaluation.matched_terms.length > 0 && (
                  <div className="text-xs text-neutral-300">
                    <span className="font-semibold text-emerald-400">Matched: </span>
                    {selectedJob.evaluation.matched_terms.join(", ")}
                  </div>
                )}
                {selectedJob.evaluation.missing_requirements.length > 0 && (
                  <div className="text-xs text-amber-300">
                    <span className="font-semibold">Missing Requirements: </span>
                    {selectedJob.evaluation.missing_requirements.join(", ")}
                  </div>
                )}
                {selectedJob.evaluation.dealbreakers.length > 0 && (
                  <div className="text-xs text-red-300">
                    <span className="font-semibold">Dealbreakers: </span>
                    {selectedJob.evaluation.dealbreakers.join(" | ")}
                  </div>
                )}
              </div>
            )}

            <div className="text-sm text-neutral-300 whitespace-pre-wrap leading-relaxed">
              {selectedJob.description_text}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
