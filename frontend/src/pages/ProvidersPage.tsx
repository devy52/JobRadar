import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { useState } from "react";
import { api } from "../api/client";

export function ProvidersPage() {
  const queryClient = useQueryClient();
  const [keywords, setKeywords] = useState("");
  const [location, setLocation] = useState("Hyderabad");
  const [country, setCountry] = useState("in");
  const [selectedPresetId, setSelectedPresetId] = useState("");
  const [includeGlobalRemoteFeeds, setIncludeGlobalRemoteFeeds] = useState(true);
  const [resultMsg, setResultMsg] = useState("");

  const providersQuery = useQuery({
    queryKey: ["providers"],
    queryFn: api.listProviders,
  });
  const presetsQuery = useQuery({
    queryKey: ["presets"],
    queryFn: api.listPresets,
  });

  const handlePresetChange = (presetId: string) => {
    setSelectedPresetId(presetId);
    const chosen = (presetsQuery.data?.items ?? []).find((p) => p.id === presetId);
    if (chosen) {
      setIncludeGlobalRemoteFeeds(chosen.filters.include_global_remote_feeds !== false);
    }
  };

  const ingestMutation = useMutation({
    mutationFn: () =>
      api.ingestProviders({
        keywords,
        location,
        country,
        include_global_remote_feeds: includeGlobalRemoteFeeds,
        preset_id: selectedPresetId || undefined,
      }),
    onSuccess: (res) => {
      setResultMsg(
        `Ingested ${res.total_fetched} fetched, ${res.total_inserted} new, ${res.total_deduplicated} deduplicated.`,
      );
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
      void queryClient.invalidateQueries({ queryKey: ["usage"] });
    },
    onError: (err: Error) => setResultMsg(err.message),
  });

  return (
    <div className="space-y-6">
      <div>
        <div className="font-mono text-[11px] uppercase tracking-[0.2em] text-neutral-500">
          07 // DATA SOURCES &amp; INGESTION
        </div>
        <h1 className="font-ndot text-3xl text-white tracking-wider mt-1">
          JOB PROVIDERS &amp; INGESTION
        </h1>
        <p className="text-sm text-neutral-400 mt-1">
          Multi-source India all-domain and global remote providers governed by docs/PROVIDERS.md.
        </p>
      </div>

      {resultMsg && (
        <div className="rounded-xl border border-neutral-700 bg-[#141414] px-4 py-2.5 font-mono text-xs text-white flex items-center gap-2">
          <span className="w-2 h-2 rounded-full bg-[#D71921] inline-block shrink-0" />
          {resultMsg}
        </div>
      )}

      <div className="nothing-card p-6 space-y-4">
        <h2 className="font-mono text-xs uppercase tracking-[0.15em] text-neutral-400">
          FETCH FRESH JOBS NOW
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <input
            type="text"
            placeholder="Keywords (e.g. Hindi Teacher, HRBP, Python)"
            value={keywords}
            onChange={(e) => setKeywords(e.target.value)}
            className="nothing-input px-3.5 py-2.5 text-sm"
          />
          <input
            type="text"
            placeholder="Location (e.g. Hyderabad, Delhi, Remote)"
            value={location}
            onChange={(e) => setLocation(e.target.value)}
            className="nothing-input px-3.5 py-2.5 text-sm"
          />
          <select
            value={country}
            onChange={(e) => setCountry(e.target.value)}
            className="nothing-input px-3.5 py-2.5 text-sm"
          >
            <option value="in" className="bg-black text-white">
              India (in)
            </option>
            <option value="us" className="bg-black text-white">
              United States (us)
            </option>
            <option value="gb" className="bg-black text-white">
              United Kingdom (gb)
            </option>
          </select>
          <select
            value={selectedPresetId}
            onChange={(e) => handlePresetChange(e.target.value)}
            className="nothing-input px-3.5 py-2.5 text-sm"
          >
            <option value="" className="bg-black text-white">
              No Preset Filter (All Default Sources)
            </option>
            {(presetsQuery.data?.items ?? []).map((p) => (
              <option key={p.id} value={p.id} className="bg-black text-white">
                Preset: {p.name}
              </option>
            ))}
          </select>
        </div>
        <label className="inline-flex items-center gap-2 font-mono text-xs text-neutral-300 cursor-pointer">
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
        <div>
          <button
            type="button"
            disabled={ingestMutation.isPending}
            onClick={() => ingestMutation.mutate()}
            className="nothing-btn-red inline-flex items-center gap-1.5 px-5 py-2.5 disabled:opacity-50"
          >
            <RefreshCw className="w-4 h-4" />
            {ingestMutation.isPending ? "Fetching..." : "Run Ingestion"}
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {(providersQuery.data?.items ?? []).map((p) => (
          <div key={p.name} className="nothing-card p-5 space-y-2">
            <div className="flex items-center justify-between">
              <div className="font-semibold text-white">{p.display_name}</div>
              <span
                className={`px-2.5 py-0.5 rounded-full font-mono text-[11px] font-medium border ${
                  p.configured
                    ? "bg-emerald-950/60 border-emerald-700/60 text-emerald-300"
                    : "bg-[#1A1A1D] border-[#2C2C30] text-neutral-400"
                }`}
              >
                {p.configured ? "Configured" : "Needs Key/Feed"}
              </span>
            </div>
            <div className="text-xs text-neutral-400">Coverage: {p.coverage}</div>
            <div className="font-mono text-[11px] text-neutral-500">Domains: {p.domains}</div>
            {p.monthly_quota !== null && (
              <div className="font-mono text-[11px] text-white pt-1">
                Monthly Quota: {p.monthly_quota.toLocaleString()} calls
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
