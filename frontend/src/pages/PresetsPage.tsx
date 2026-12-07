import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { api } from "../api/client";

export function PresetsPage() {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [domains, setDomains] = useState("all");
  const [titles, setTitles] = useState("");
  const [cities, setCities] = useState("");
  const [workModes, setWorkModes] = useState("onsite, hybrid, remote");
  const [mustHave, setMustHave] = useState("");
  const [excludedKeywords, setExcludedKeywords] = useState("");
  const [minSalary, setMinSalary] = useState("");
  const [directOnly, setDirectOnly] = useState(true);
  const [useLlm, setUseLlm] = useState(true);
  const [includeGlobalRemoteFeeds, setIncludeGlobalRemoteFeeds] = useState(true);

  const presetsQuery = useQuery({
    queryKey: ["presets"],
    queryFn: api.listPresets,
  });

  const createMutation = useMutation({
    mutationFn: () =>
      api.createPreset({
        name,
        is_default: true,
        filters: {
          domains: domains
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
          target_titles: titles
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
          excluded_titles: [],
          allowed_work_modes: workModes
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
          allowed_countries: [],
          allowed_cities: cities
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
          employment_types: [],
          min_salary: minSalary ? Number(minSalary) : null,
          salary_currency: "INR",
          undisclosed_salary_policy: "allow",
          must_have_keywords: mustHave
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
          nice_to_have_keywords: [],
          excluded_keywords: excludedKeywords
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
          included_companies: [],
          excluded_companies: [],
          include_global_remote_feeds: includeGlobalRemoteFeeds,
          allowed_providers: [],
          excluded_providers: [],
          direct_only: directOnly,
          freshness_days: 30,
          strong_match_threshold: 80,
          use_llm_judge: useLlm,
        },
      }),
    onSuccess: () => {
      setName("");
      void queryClient.invalidateQueries({ queryKey: ["presets"] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: api.deletePreset,
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["presets"] }),
  });

  return (
    <div className="space-y-6">
      <div>
        <div className="font-mono text-[11px] uppercase tracking-[0.2em] text-neutral-500">
          03 // SEARCH CUSTOMIZATIONS
        </div>
        <h1 className="font-ndot text-3xl text-white tracking-wider mt-1">
          SEARCH CUSTOMIZATIONS &amp; PRESETS
        </h1>
        <p className="text-sm text-neutral-400 mt-1">
          Configure strict Gate 2 constraints and Gate 4 precision judging preferences on top of your
          saved Profile.
        </p>
      </div>

      <div className="nothing-card p-6 space-y-4">
        <h2 className="font-mono text-xs uppercase tracking-[0.15em] text-neutral-400">
          CREATE SEARCH PRESET
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <input
            type="text"
            placeholder="Preset Name (e.g. Hyderabad PGT Hindi)"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="nothing-input px-3.5 py-2.5 text-sm"
          />
          <input
            type="text"
            placeholder="Domains (all, education_academia, human_resources, tech)"
            value={domains}
            onChange={(e) => setDomains(e.target.value)}
            className="nothing-input px-3.5 py-2.5 text-sm"
          />
          <input
            type="text"
            placeholder="Target Titles (PGT Hindi Teacher, Assistant Professor)"
            value={titles}
            onChange={(e) => setTitles(e.target.value)}
            className="nothing-input px-3.5 py-2.5 text-sm"
          />
          <input
            type="text"
            placeholder="Allowed Cities (Hyderabad, Bengaluru, Delhi)"
            value={cities}
            onChange={(e) => setCities(e.target.value)}
            className="nothing-input px-3.5 py-2.5 text-sm"
          />
          <input
            type="text"
            placeholder="Work Modes (onsite, hybrid, remote)"
            value={workModes}
            onChange={(e) => setWorkModes(e.target.value)}
            className="nothing-input px-3.5 py-2.5 text-sm"
          />
          <input
            type="number"
            placeholder="Minimum Annual Salary (optional)"
            value={minSalary}
            onChange={(e) => setMinSalary(e.target.value)}
            className="nothing-input px-3.5 py-2.5 text-sm"
          />
          <input
            type="text"
            placeholder="Must-Have Keywords/Credentials (B.Ed, CTET, UGC NET)"
            value={mustHave}
            onChange={(e) => setMustHave(e.target.value)}
            className="nothing-input px-3.5 py-2.5 text-sm"
          />
          <input
            type="text"
            placeholder="Excluded Keywords (crypto, unpaid)"
            value={excludedKeywords}
            onChange={(e) => setExcludedKeywords(e.target.value)}
            className="nothing-input px-3.5 py-2.5 text-sm"
          />
        </div>
        <div className="flex flex-wrap gap-6 text-xs text-neutral-300 font-mono">
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={directOnly}
              onChange={(e) => setDirectOnly(e.target.checked)}
              className="accent-[#D71921]"
            />
            Exclude Staffing Agencies (Direct Employers Only)
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={useLlm}
              onChange={(e) => setUseLlm(e.target.checked)}
              className="accent-[#D71921]"
            />
            Use Free-Tier LLM Judge (NVIDIA Build / Gemini / OpenRouter)
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={includeGlobalRemoteFeeds}
              onChange={(e) => setIncludeGlobalRemoteFeeds(e.target.checked)}
              className="accent-[#D71921]"
            />
            Include Global Remote Tech Feeds (Remotive, Arbeitnow, RemoteOK):{" "}
            <span className="font-semibold text-white">
              {includeGlobalRemoteFeeds ? "Yes" : "No"}
            </span>
          </label>
        </div>
        <button
          type="button"
          disabled={!name.trim() || createMutation.isPending}
          onClick={() => createMutation.mutate()}
          className="nothing-btn-primary inline-flex items-center gap-1.5 px-5 py-2.5 disabled:opacity-50"
        >
          <Plus className="w-4 h-4" />
          Save Preset
        </button>
      </div>

      <div className="space-y-3">
        {(presetsQuery.data?.items ?? []).map((p) => (
          <div
            key={p.id}
            className="nothing-card p-4 flex items-center justify-between"
          >
            <div>
              <div className="font-semibold text-white flex items-center gap-2">
                {p.name}
                {p.is_default && (
                  <span className="font-mono text-[10px] uppercase bg-white text-black px-2 py-0.5 rounded-full font-semibold">
                    Default
                  </span>
                )}
              </div>
              <div className="font-mono text-[11px] text-neutral-400 mt-1">
                Domains: {p.filters.domains.join(", ") || "all"} // Cities:{" "}
                {p.filters.allowed_cities.join(", ") || "any"} // Direct Only:{" "}
                {p.filters.direct_only ? "Yes" : "No"} // Global Remote Tech Feeds:{" "}
                {p.filters.include_global_remote_feeds === false ? "No" : "Yes"}
              </div>
            </div>
            <button
              type="button"
              onClick={() => deleteMutation.mutate(p.id)}
              className="text-neutral-500 hover:text-[#D71921]"
              aria-label="Delete preset"
            >
              <Trash2 className="w-4 h-4" />
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
