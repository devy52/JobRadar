import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ExternalLink, Trash2 } from "lucide-react";
import { useState } from "react";
import { api } from "../api/client";
import type { ApplicationStatus } from "../api/types";
import { AlertsPage } from "./AlertsPage";

const COLUMNS: Array<{ key: ApplicationStatus; label: string }> = [
  { key: "saved", label: "Saved" },
  { key: "applied", label: "Applied" },
  { key: "interviewing", label: "Interviewing" },
  { key: "offer", label: "Offer" },
  { key: "rejected", label: "Rejected" },
  { key: "archived", label: "Archived" },
];

export function TrackerPage() {
  const queryClient = useQueryClient();
  const [subTab, setSubTab] = useState<"applications" | "alerts">("applications");
  const [viewMode, setViewMode] = useState<"kanban" | "list">("kanban");

  const appsQuery = useQuery({
    queryKey: ["applications"],
    queryFn: () => api.listApplications(),
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, status, notes }: { id: string; status?: ApplicationStatus; notes?: string }) =>
      api.updateApplication(id, { status, notes }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["applications"] }),
  });

  const deleteMutation = useMutation({
    mutationFn: api.deleteApplication,
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["applications"] }),
  });

  const items = appsQuery.data?.items ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="font-mono text-[11px] uppercase tracking-[0.2em] text-neutral-500">
            03 // PIPELINE &amp; ALERTS
          </div>
          <h1 className="font-ndot text-3xl text-white tracking-wider mt-1">TRACKER</h1>
        </div>
        <div className="inline-flex rounded-full bg-[#0A0A0A] border border-[#262626] p-1 font-mono text-xs uppercase tracking-wider">
          <button
            type="button"
            onClick={() => setSubTab("applications")}
            className={`px-4 py-2 rounded-full transition ${
              subTab === "applications"
                ? "bg-white text-black font-semibold"
                : "text-neutral-400 hover:text-white"
            }`}
          >
            Applications ({items.length})
          </button>
          <button
            type="button"
            onClick={() => setSubTab("alerts")}
            className={`px-4 py-2 rounded-full transition ${
              subTab === "alerts"
                ? "bg-white text-black font-semibold"
                : "text-neutral-400 hover:text-white"
            }`}
          >
            Alerts &amp; Schedules
          </button>
        </div>
      </div>

      {subTab === "alerts" ? (
        <AlertsPage />
      ) : (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <p className="text-sm text-neutral-400">
              Track stages with preserved JD snapshots and ATS scores at application time.
            </p>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setViewMode("kanban")}
                className={`px-4 py-1.5 rounded-full font-mono text-xs uppercase border transition ${
                  viewMode === "kanban"
                    ? "bg-white text-black border-white font-semibold"
                    : "bg-[#111111] text-neutral-300 border-[#262626]"
                }`}
              >
                Kanban
              </button>
              <button
                type="button"
                onClick={() => setViewMode("list")}
                className={`px-4 py-1.5 rounded-full font-mono text-xs uppercase border transition ${
                  viewMode === "list"
                    ? "bg-white text-black border-white font-semibold"
                    : "bg-[#111111] text-neutral-300 border-[#262626]"
                }`}
              >
                List
              </button>
            </div>
          </div>

          {viewMode === "kanban" ? (
            <div className="grid grid-cols-1 md:grid-cols-3 xl:grid-cols-6 gap-4 items-start">
              {COLUMNS.map((col) => {
                const colItems = items.filter((i) => i.status === col.key);
                return (
                  <div
                    key={col.key}
                    className="bg-[#0B0B0C] border border-[#222222] rounded-2xl p-3 space-y-2.5"
                  >
                    <div className="flex items-center justify-between font-mono text-[11px] uppercase tracking-wider text-neutral-400">
                      <span>{col.label}</span>
                      <span className="text-white">{colItems.length}</span>
                    </div>
                    {colItems.length === 0 ? (
                      <div className="text-[11px] font-mono text-neutral-600 py-1">No jobs</div>
                    ) : (
                      <div
                        data-testid={`kanban-list-${col.key}`}
                        className="space-y-2.5 max-h-[540px] overflow-y-auto pr-1"
                      >
                        {colItems.map((app) => (
                          <div
                            key={app.id}
                            className="bg-[#141416] rounded-xl border border-[#2A2A2D] p-3 space-y-2"
                          >
                            <div className="font-semibold text-sm text-white">{app.title}</div>
                            <div className="text-xs text-neutral-400">{app.company}</div>
                            {app.ats_score_snapshot !== null && (
                              <div className="font-mono text-[11px] text-emerald-400">
                                ATS Snapshot: {app.ats_score_snapshot}%
                              </div>
                            )}
                            <select
                              value={app.status}
                              onChange={(e) =>
                                updateMutation.mutate({
                                  id: app.id,
                                  status: e.target.value as ApplicationStatus,
                                })
                              }
                              className="nothing-input w-full px-2 py-1 text-xs"
                            >
                              {COLUMNS.map((c) => (
                                <option key={c.key} value={c.key} className="bg-black text-white">
                                  {c.label}
                                </option>
                              ))}
                            </select>
                            <div className="flex items-center justify-between pt-1">
                              <a
                                href={app.canonical_url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 font-mono text-[11px] text-neutral-300 hover:text-white underline"
                              >
                                Posting <ExternalLink className="w-3 h-3" />
                              </a>
                              <button
                                type="button"
                                onClick={() => deleteMutation.mutate(app.id)}
                                className="text-neutral-500 hover:text-[#D71921]"
                                aria-label="Remove application"
                              >
                                <Trash2 className="w-3.5 h-3.5" />
                              </button>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="nothing-card overflow-hidden">
              <table className="w-full text-sm text-left">
                <thead className="bg-[#0B0B0C] border-b border-[#262626] font-mono text-[11px] uppercase text-neutral-400">
                  <tr>
                    <th className="px-4 py-3">Role</th>
                    <th className="px-4 py-3">Company</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">ATS Snapshot</th>
                    <th className="px-4 py-3">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#222222]">
                  {items.map((app) => (
                    <tr key={app.id}>
                      <td className="px-4 py-3 font-medium text-white">{app.title}</td>
                      <td className="px-4 py-3 text-neutral-400">{app.company}</td>
                      <td className="px-4 py-3">
                        <select
                          value={app.status}
                          onChange={(e) =>
                            updateMutation.mutate({
                              id: app.id,
                              status: e.target.value as ApplicationStatus,
                            })
                          }
                          className="nothing-input px-2 py-1 text-xs"
                        >
                          {COLUMNS.map((c) => (
                            <option key={c.key} value={c.key} className="bg-black text-white">
                              {c.label}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="px-4 py-3 font-mono text-xs text-neutral-300">
                        {app.ats_score_snapshot !== null ? `${app.ats_score_snapshot}%` : "—"}
                      </td>
                      <td className="px-4 py-3">
                        <button
                          type="button"
                          onClick={() => deleteMutation.mutate(app.id)}
                          className="font-mono text-xs text-[#D71921] hover:underline"
                        >
                          Delete
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
