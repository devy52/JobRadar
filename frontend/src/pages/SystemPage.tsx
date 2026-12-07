import { useState } from "react";
import { ProvidersPage } from "./ProvidersPage";
import { UsagePage } from "./UsagePage";

export function SystemPage() {
  const [tab, setTab] = useState<"providers" | "usage">("providers");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="inline-flex rounded-full bg-[#0A0A0A] border border-[#262626] p-1 font-mono text-xs uppercase tracking-wider">
          <button
            type="button"
            onClick={() => setTab("providers")}
            className={`px-4 py-2 rounded-full transition ${
              tab === "providers"
                ? "bg-white text-black font-semibold"
                : "text-neutral-400 hover:text-white"
            }`}
          >
            Data Providers
          </button>
          <button
            type="button"
            onClick={() => setTab("usage")}
            className={`px-4 py-2 rounded-full transition ${
              tab === "usage"
                ? "bg-white text-black font-semibold"
                : "text-neutral-400 hover:text-white"
            }`}
          >
            API Quotas &amp; Usage
          </button>
        </div>
      </div>

      {tab === "providers" ? <ProvidersPage /> : <UsagePage />}
    </div>
  );
}
