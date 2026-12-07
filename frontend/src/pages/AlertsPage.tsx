import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BellPlus, Check, ExternalLink, Pause, Play, RefreshCw, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../api/client";

const FREQUENCY_OPTIONS = [
  { label: "Daily at 9:00 AM", cron: "0 9 * * *" },
  { label: "Twice Daily (9 AM & 6 PM)", cron: "0 9,18 * * *" },
  { label: "Every Monday at 9:00 AM", cron: "0 9 * * 1" },
];

function formatFrequency(cronExpr: string): string {
  const match = FREQUENCY_OPTIONS.find((opt) => opt.cron === cronExpr.trim());
  if (match) return match.label;
  return "Custom schedule";
}

export function AlertsPage() {
  const queryClient = useQueryClient();
  const [presetId, setPresetId] = useState("");
  const [cronExpr, setCronExpr] = useState("0 9 * * *");
  const [statusMsg, setStatusMsg] = useState("");

  const presetsQuery = useQuery({ queryKey: ["presets"], queryFn: api.listPresets });
  const schedulesQuery = useQuery({
    queryKey: ["alerts", "schedules"],
    queryFn: api.listSchedules,
  });
  const inboxQuery = useQuery({ queryKey: ["alerts", "inbox"], queryFn: api.getAlertInbox });

  useEffect(() => {
    const presets = presetsQuery.data?.items ?? [];
    if (!presetId && presets.length > 0) {
      const def = presets.find((p) => p.is_default) ?? presets[0];
      setPresetId(def.id);
    }
  }, [presetsQuery.data, presetId]);

  const createMutation = useMutation({
    mutationFn: () =>
      api.createSchedule({
        preset_id: presetId,
        cron_expr: cronExpr,
      }),
    onSuccess: () => {
      setStatusMsg("Job alert turned on.");
      void queryClient.invalidateQueries({ queryKey: ["alerts", "schedules"] });
    },
    onError: (err: Error) => setStatusMsg(err.message),
  });

  const toggleMutation = useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) =>
      api.updateSchedule(id, { enabled }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["alerts", "schedules"] }),
  });

  const deleteMutation = useMutation({
    mutationFn: api.deleteSchedule,
    onSuccess: () => {
      setStatusMsg("Job alert removed.");
      void queryClient.invalidateQueries({ queryKey: ["alerts", "schedules"] });
    },
  });

  const runMutation = useMutation({
    mutationFn: api.runSchedule,
    onSuccess: (res) => {
      setStatusMsg(
        `Check complete: scanned ${res.evaluated_count} jobs, ${res.new_alerts_created} new match alerts.`,
      );
      void queryClient.invalidateQueries({ queryKey: ["alerts"] });
    },
  });

  const readMutation = useMutation({
    mutationFn: api.markAlertRead,
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["alerts", "inbox"] }),
  });

  const schedules = schedulesQuery.data?.items ?? [];
  const inboxItems = inboxQuery.data?.items ?? [];

  return (
    <div className="space-y-6">
      <div>
        <div className="font-mono text-[11px] uppercase tracking-[0.2em] text-neutral-500">
          04 // JOB ALERTS
        </div>
        <h1 className="font-ndot text-3xl text-white tracking-wider mt-1">JOB ALERTS</h1>
        <p className="text-sm text-neutral-400 mt-1">
          Automatically check for new Strong Match jobs using your saved Job Search profile and get
          notified here without duplicate alerts.
        </p>
      </div>

      {statusMsg && (
        <div className="rounded-xl border border-neutral-700 bg-[#141414] px-4 py-2.5 font-mono text-xs text-white flex items-center gap-2">
          <span className="w-2 h-2 rounded-full bg-[#D71921] inline-block shrink-0" />
          {statusMsg}
        </div>
      )}

      <div className="nothing-card p-6 space-y-4">
        <h2 className="font-mono text-xs uppercase tracking-[0.15em] text-neutral-400">
          CREATE A JOB ALERT
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 items-center">
          <select
            aria-label="Job Search Profile"
            value={presetId}
            onChange={(e) => setPresetId(e.target.value)}
            className="nothing-input px-3.5 py-2.5 text-sm"
          >
            <option value="" className="bg-black text-white">
              Select Saved Search
            </option>
            {(presetsQuery.data?.items ?? []).map((p) => (
              <option key={p.id} value={p.id} className="bg-black text-white">
                {p.name}
              </option>
            ))}
          </select>

          <select
            aria-label="Alert Frequency"
            value={cronExpr}
            onChange={(e) => setCronExpr(e.target.value)}
            className="nothing-input px-3.5 py-2.5 text-sm"
          >
            {FREQUENCY_OPTIONS.map((opt) => (
              <option key={opt.cron} value={opt.cron} className="bg-black text-white">
                {opt.label}
              </option>
            ))}
          </select>

          <button
            type="button"
            disabled={!presetId || createMutation.isPending}
            onClick={() => createMutation.mutate()}
            className="nothing-btn-primary inline-flex items-center justify-center gap-1.5 px-5 py-2.5 disabled:opacity-50"
          >
            <BellPlus className="w-4 h-4" />
            {createMutation.isPending ? "Saving..." : "Enable Job Alert"}
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="nothing-card p-6 space-y-3">
          <h2 className="font-mono text-xs uppercase tracking-[0.15em] text-neutral-400">
            YOUR ACTIVE ALERTS ({schedules.length})
          </h2>
          {schedules.length === 0 ? (
            <div className="rounded-xl border border-dashed border-[#262626] p-4 text-xs text-neutral-500">
              No active job alerts yet. Choose a search and frequency above to turn one on.
            </div>
          ) : (
            schedules.map((s) => (
              <div
                key={s.id}
                className="rounded-xl border border-[#262626] bg-[#0A0A0A] p-3.5 flex flex-wrap items-center justify-between gap-3"
              >
                <div>
                  <div className="font-medium text-sm text-white flex items-center gap-2">
                    <span>{s.preset_name}</span>
                    <span
                      className={`font-mono text-[10px] uppercase px-2 py-0.5 rounded-full ${
                        s.enabled
                          ? "bg-emerald-950/60 text-emerald-300 border border-emerald-800/60"
                          : "bg-[#1A1A1D] text-neutral-400 border border-[#2E2E32]"
                      }`}
                    >
                      {s.enabled ? "Active" : "Paused"}
                    </span>
                  </div>
                  <div className="font-mono text-[11px] text-neutral-400 mt-0.5">
                    {formatFrequency(s.cron_expr)}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => toggleMutation.mutate({ id: s.id, enabled: !s.enabled })}
                    className="nothing-btn-ghost inline-flex items-center gap-1 px-3 py-1.5"
                    aria-label={s.enabled ? "Pause alert" : "Resume alert"}
                  >
                    {s.enabled ? <Pause className="w-3 h-3" /> : <Play className="w-3 h-3" />}
                    {s.enabled ? "Pause" : "Resume"}
                  </button>
                  <button
                    type="button"
                    onClick={() => runMutation.mutate(s.id)}
                    className="nothing-btn-red inline-flex items-center gap-1 px-3.5 py-1.5"
                  >
                    <RefreshCw className="w-3 h-3" />
                    Check Now
                  </button>
                  <button
                    type="button"
                    onClick={() => deleteMutation.mutate(s.id)}
                    className="text-neutral-500 hover:text-[#D71921] p-1 transition"
                    aria-label={`Delete alert ${s.preset_name}`}
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>

        <div className="nothing-card p-6 space-y-3">
          <h2 className="font-mono text-xs uppercase tracking-[0.15em] text-neutral-400">
            NEW MATCH NOTIFICATIONS ({inboxQuery.data?.unread_count ?? 0} UNREAD)
          </h2>
          {inboxItems.length === 0 ? (
            <div className="rounded-xl border border-dashed border-[#262626] p-4 text-xs text-neutral-500">
              New Strong Match alerts appear here whenever an alert check finds unseen jobs.
            </div>
          ) : (
            inboxItems.map((item) => (
              <div
                key={item.id}
                className={`rounded-xl border p-3.5 flex items-center justify-between gap-3 ${
                  item.is_read
                    ? "border-[#262626] bg-[#0A0A0A]"
                    : "border-[#D71921]/70 bg-[#D71921]/10"
                }`}
              >
                <div className="min-w-0">
                  <a
                    href={item.canonical_url}
                    target="_blank"
                    rel="noreferrer"
                    className="font-medium text-sm text-white hover:underline inline-flex items-center gap-1"
                  >
                    <span className="truncate">{item.title}</span>
                    <ExternalLink className="w-3 h-3 shrink-0" />
                  </a>
                  <div className="font-mono text-[11px] text-neutral-400 mt-0.5">
                    {item.company} // {item.location} // Relevance {item.relevance_score}%
                  </div>
                </div>
                {!item.is_read && (
                  <button
                    type="button"
                    onClick={() => readMutation.mutate(item.id)}
                    className="nothing-btn-ghost inline-flex items-center gap-1 px-3 py-1 shrink-0"
                  >
                    <Check className="w-3 h-3" />
                    Mark Read
                  </button>
                )}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
