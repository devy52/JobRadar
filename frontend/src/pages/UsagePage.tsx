import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";

export function UsagePage() {
  const usageQuery = useQuery({
    queryKey: ["usage"],
    queryFn: api.getUsageDashboard,
  });

  const items = usageQuery.data?.items ?? [];
  const adzuna = items.find((i) => i.provider_name === "adzuna");
  const adzPct =
    adzuna && adzuna.monthly_quota
      ? Math.min(100, Math.round((adzuna.live_calls_month / adzuna.monthly_quota) * 100))
      : 0;

  return (
    <div className="space-y-6">
      <div>
        <div className="font-mono text-[11px] uppercase tracking-[0.2em] text-neutral-500">
          05 // TELEMETRY &amp; QUOTAS
        </div>
        <h1 className="font-ndot text-3xl text-white tracking-wider mt-1">
          API USAGE &amp; QUOTA DASHBOARD
        </h1>
        <p className="text-sm text-neutral-400 mt-1">
          Monitor live external provider calls, cache hit efficiency, and Adzuna monthly quota.
        </p>
      </div>

      {adzuna && adzuna.monthly_quota !== null && (
        <div className="nothing-card p-6 space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="font-semibold text-white">Adzuna Free-Tier Quota</h2>
              <p className="font-mono text-[11px] text-neutral-400 mt-0.5">
                1,000 calls/month limit // Soft warning at 80% // Safety hard stop at 95%
              </p>
            </div>
            <div className="font-mono text-sm font-bold text-white">
              {adzuna.live_calls_month} / {adzuna.monthly_quota} calls
            </div>
          </div>
          <div className="w-full h-2.5 bg-[#0A0A0A] border border-[#262626] rounded-full overflow-hidden">
            <div
              className={`h-full transition-all ${
                adzuna.hard_stop_reached
                  ? "bg-[#D71921]"
                  : adzuna.soft_warn_reached
                    ? "bg-amber-400"
                    : "bg-white"
              }`}
              style={{ width: `${adzPct}%` }}
            />
          </div>
          <div className="flex justify-between font-mono text-xs text-neutral-400">
            <span>Remaining: {adzuna.remaining_quota ?? 0}</span>
            <span>Cache Hit Rate: {adzuna.cache_hit_rate_pct}%</span>
          </div>
        </div>
      )}

      <div className="nothing-card overflow-x-auto">
        <table className="w-full text-sm text-left">
          <thead className="bg-[#0B0B0C] border-b border-[#262626] font-mono text-[11px] uppercase text-neutral-400">
            <tr>
              <th className="px-4 py-3">Provider</th>
              <th className="px-4 py-3">Configured</th>
              <th className="px-4 py-3">Today</th>
              <th className="px-4 py-3">Month Live</th>
              <th className="px-4 py-3">Cache Hits</th>
              <th className="px-4 py-3">Hit Rate</th>
              <th className="px-4 py-3">Last Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#222222] font-mono text-xs">
            {items.map((row) => (
              <tr key={row.provider_name}>
                <td className="px-4 py-3 font-sans text-sm font-medium text-white">
                  {row.display_name}
                </td>
                <td className="px-4 py-3">
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-[11px] font-medium border ${
                      row.configured
                        ? "bg-emerald-950/60 border-emerald-700/60 text-emerald-300"
                        : "bg-[#1A1A1D] border-[#2C2C30] text-neutral-400"
                    }`}
                  >
                    {row.configured ? "Ready" : "Missing Key"}
                  </span>
                </td>
                <td className="px-4 py-3 text-neutral-200">{row.live_calls_today}</td>
                <td className="px-4 py-3 text-neutral-200">{row.live_calls_month}</td>
                <td className="px-4 py-3 text-neutral-200">{row.cached_hits_month}</td>
                <td className="px-4 py-3 text-neutral-200">{row.cache_hit_rate_pct}%</td>
                <td className="px-4 py-3 text-neutral-500">
                  {row.last_status_code ?? "—"}
                  {row.last_error ? ` (${row.last_error})` : ""}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
