import { ShieldCheck } from "lucide-react";
import { type FormEvent, useState } from "react";
import { api } from "../api/client";

interface AuthPageProps {
  onAuthenticated: () => void;
}

export function AuthPage({ onAuthenticated }: AuthPageProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [errorMsg, setErrorMsg] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setErrorMsg("");
    setSubmitting(true);
    try {
      if (mode === "register") {
        await api.register({
          email: email.trim(),
          display_name: displayName.trim(),
          password,
        });
      } else {
        await api.login({ email: email.trim(), password });
      }
      onAuthenticated();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen nothing-grid flex items-center justify-center px-4 text-neutral-100">
      <div className="max-w-md w-full nothing-card p-8 space-y-6 shadow-2xl">
        <div className="flex items-center gap-3">
          <div className="w-11 h-11 rounded-2xl bg-[#D71921] text-white flex items-center justify-center">
            <ShieldCheck className="w-6 h-6" />
          </div>
          <div>
            <h1 className="font-ndot text-2xl tracking-wider text-white uppercase">Job Radar</h1>
            <p className="font-mono text-[10px] uppercase tracking-[0.18em] text-neutral-500">
              MIT JOB DISCOVERY // ATS // TRACKER
            </p>
          </div>
        </div>

        <p className="text-xs text-neutral-400 leading-relaxed">
          Supports 2–3+ isolated local accounts with zero external cloud setup. Create separate
          accounts to keep resumes, profiles, presets, and tracked applications isolated.
        </p>

        <div className="grid grid-cols-2 rounded-full bg-[#0A0A0A] border border-[#262626] p-1 font-mono text-xs uppercase tracking-wider">
          <button
            type="button"
            onClick={() => {
              setMode("login");
              setErrorMsg("");
            }}
            className={`py-2 rounded-full transition ${
              mode === "login"
                ? "bg-white text-black font-semibold"
                : "text-neutral-400 hover:text-white"
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("register");
              setErrorMsg("");
            }}
            className={`py-2 rounded-full transition ${
              mode === "register"
                ? "bg-white text-black font-semibold"
                : "text-neutral-400 hover:text-white"
            }`}
          >
            Create Account
          </button>
        </div>

        {errorMsg && (
          <div className="rounded-xl bg-[#D71921]/10 border border-[#D71921]/60 px-3.5 py-2.5 font-mono text-xs text-red-200">
            {errorMsg}
          </div>
        )}

        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
          {mode === "register" && (
            <div>
              <label className="block font-mono text-[11px] uppercase text-neutral-400 mb-1">
                Display Name
              </label>
              <input
                type="text"
                required
                placeholder="e.g. Anita Yadav"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                className="nothing-input w-full px-3.5 py-2.5 text-sm"
              />
            </div>
          )}

          <div>
            <label className="block font-mono text-[11px] uppercase text-neutral-400 mb-1">
              Email
            </label>
            <input
              type="email"
              required
              placeholder="name@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="nothing-input w-full px-3.5 py-2.5 text-sm"
            />
          </div>

          <div>
            <label className="block font-mono text-[11px] uppercase text-neutral-400 mb-1">
              Password{" "}
              {mode === "register" && <span className="text-neutral-600">(MIN 8 CHARS)</span>}
            </label>
            <input
              type="password"
              required
              minLength={mode === "register" ? 8 : 1}
              placeholder="Enter password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="nothing-input w-full px-3.5 py-2.5 text-sm"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="nothing-btn-primary w-full py-3 disabled:opacity-50"
          >
            {submitting
              ? "PLEASE WAIT..."
              : mode === "register"
                ? "CREATE LOCAL ACCOUNT"
                : "SIGN IN"}
          </button>
        </form>
      </div>
    </div>
  );
}
