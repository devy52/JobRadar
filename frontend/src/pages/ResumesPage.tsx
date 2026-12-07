import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Trash2, Upload } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { AtsScoreResponse } from "../api/types";

export function ResumesPage() {
  const queryClient = useQueryClient();
  const [label, setLabel] = useState("");
  const [jdText, setJdText] = useState("");
  const [atsResult, setAtsResult] = useState<AtsScoreResponse | null>(null);
  const [message, setMessage] = useState("");

  const resumesQuery = useQuery({
    queryKey: ["resumes"],
    queryFn: api.listResumes,
  });

  const uploadMutation = useMutation({
    mutationFn: (file: File) => api.uploadResume(file, label || undefined),
    onSuccess: () => {
      setLabel("");
      setMessage("Resume parsed and activated. Open Profile tab to review all extracted details.");
      void queryClient.invalidateQueries({ queryKey: ["resumes"] });
      void queryClient.invalidateQueries({ queryKey: ["profile"] });
    },
    onError: (err: Error) => setMessage(err.message),
  });

  const activateMutation = useMutation({
    mutationFn: api.activateResume,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["resumes"] });
      void queryClient.invalidateQueries({ queryKey: ["profile"] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: api.deleteResume,
    onSuccess: () => {
      queryClient.removeQueries({ queryKey: ["profile"] });
      setMessage("Resume deleted.");
      void queryClient.invalidateQueries({ queryKey: ["resumes"] });
      void queryClient.invalidateQueries({ queryKey: ["profile"] });
    },
    onError: (err: Error) => setMessage(err.message),
  });

  const resumes = resumesQuery.data?.items ?? [];
  const activeResume = resumes.find((r) => r.is_active) ?? resumes[0];

  const atsMutation = useMutation({
    mutationFn: () => {
      if (!activeResume) throw new Error("Upload a resume first.");
      return api.scoreResumeAts(activeResume.id, { jd_text: jdText });
    },
    onSuccess: (res) => setAtsResult(res),
    onError: (err: Error) => setMessage(err.message),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="font-mono text-[11px] uppercase tracking-[0.2em] text-neutral-500">
            02 // RESUMES &amp; ATS SCORER
          </div>
          <h1 className="font-ndot text-3xl text-white tracking-wider mt-1">
            RESUMES &amp; ATS WORKBENCH
          </h1>
          <p className="text-sm text-neutral-400 mt-1">
            Manage resume versions and run deterministic JD compatibility checks.
          </p>
        </div>
        <Link
          to="/profile"
          className="nothing-btn-ghost px-4 py-2 inline-flex items-center gap-2"
        >
          Open Full Profile Form
          <ArrowRight className="w-3.5 h-3.5" />
        </Link>
      </div>

      {message && (
        <div className="rounded-xl border border-neutral-700 bg-[#141414] px-4 py-2.5 font-mono text-xs text-white flex items-center gap-2">
          <span className="w-2 h-2 rounded-full bg-[#D71921] inline-block shrink-0" />
          {message}
        </div>
      )}

      <div className="nothing-card p-6 space-y-4">
        <h2 className="font-mono text-xs uppercase tracking-[0.15em] text-neutral-400">
          UPLOAD RESUME (.PDF, .DOCX, .TXT)
        </h2>
        <div className="flex flex-wrap gap-3">
          <input
            type="text"
            placeholder="Optional version label (e.g. Academic CV)"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            className="nothing-input flex-1 min-w-[220px] px-3.5 py-2.5 text-sm"
          />
          <label className="nothing-btn-red inline-flex items-center gap-2 px-5 py-2.5 cursor-pointer">
            <Upload className="w-4 h-4" />
            Choose File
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

        <div className="space-y-2 pt-2">
          {resumes.map((r) => (
            <div
              key={r.id}
              className="flex items-center justify-between rounded-xl border border-[#262626] bg-[#0A0A0A] px-4 py-3 text-sm"
            >
              <div>
                <div className="font-medium text-white flex items-center gap-2">
                  {r.is_active && <span className="w-2 h-2 rounded-full bg-[#D71921]" />}
                  {r.label}
                  {r.is_active && (
                    <span className="font-mono text-[10px] uppercase bg-white text-black px-2 py-0.5 rounded-full font-semibold">
                      Active
                    </span>
                  )}
                </div>
                <div className="font-mono text-[11px] text-neutral-500 mt-0.5">
                  {r.filename} // {r.word_count} WORDS
                </div>
              </div>
              <div className="flex items-center gap-3">
                {!r.is_active && (
                  <button
                    type="button"
                    onClick={() => activateMutation.mutate(r.id)}
                    className="font-mono text-xs uppercase text-neutral-300 hover:text-white underline"
                  >
                    Activate
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => deleteMutation.mutate(r.id)}
                  className="text-neutral-500 hover:text-[#D71921]"
                  aria-label="Delete resume"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="nothing-card p-6 space-y-4">
        <h2 className="font-mono text-xs uppercase tracking-[0.15em] text-neutral-400">
          DETERMINISTIC ATS SCORER
        </h2>
        <textarea
          rows={5}
          placeholder="Paste a target Job Description here (minimum 20 characters)..."
          value={jdText}
          onChange={(e) => setJdText(e.target.value)}
          className="nothing-input w-full px-3.5 py-2.5 text-sm"
        />
        <button
          type="button"
          disabled={!activeResume || jdText.trim().length < 20 || atsMutation.isPending}
          onClick={() => atsMutation.mutate()}
          className="nothing-btn-primary px-5 py-2.5 disabled:opacity-50"
        >
          {atsMutation.isPending ? "SCORING..." : "RUN ATS SCORE"}
        </button>

        {atsResult && (
          <div className="rounded-xl bg-[#0A0A0A] border border-[#262626] p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-ndot text-2xl text-white">
                ATS SCORE: {atsResult.overall_score} / 100 ({atsResult.grade.toUpperCase()})
              </div>
              <div className="font-mono text-xs text-neutral-400">
                KW {atsResult.subscores.keywords}% // SEC {atsResult.subscores.sections}% // IMP{" "}
                {atsResult.subscores.impact}% // HYG {atsResult.subscores.hygiene}%
              </div>
            </div>
            <div className="text-xs text-emerald-400">
              <strong>Matched:</strong> {atsResult.matched_keywords.join(", ") || "None"}
            </div>
            <div className="text-xs text-red-300">
              <strong>Missing Required:</strong>{" "}
              {atsResult.missing_required_keywords.join(", ") || "None"}
            </div>
            {atsResult.recommendations.length > 0 && (
              <ul className="list-disc pl-5 text-xs text-neutral-400 space-y-1">
                {atsResult.recommendations.map((rec) => (
                  <li key={rec}>{rec}</li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
