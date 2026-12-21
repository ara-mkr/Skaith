"use client";

import { useEffect, useState } from "react";
import {
  fetchSettings,
  saveRoleProvider,
  saveSecretKey,
  type SettingsPayload,
} from "@/lib/api";

const PROVIDERS = ["ollama", "anthropic", "openai", "gemini"];

export default function SettingsPage() {
  const [data, setData] = useState<SettingsPayload | null>(null);
  const [secretKeyName, setSecretKeyName] = useState("ALPACA_API_KEY");
  const [secretValue, setSecretValue] = useState("");
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    fetchSettings()
      .then(setData)
      .catch(() => {});
  }, []);

  async function handleSaveSecret(e: React.FormEvent) {
    e.preventDefault();
    setNotice(null);
    try {
      await saveSecretKey(secretKeyName, secretValue);
      setSecretValue("");
      const next = await fetchSettings();
      setData(next);
      setNotice(`Encrypted and stored ${secretKeyName} (value cleared from browser).`);
    } catch (err: unknown) {
      setNotice(err instanceof Error ? err.message : "Failed to save key");
    }
  }

  async function handleRoleChange(role: string, provider: string) {
    try {
      const res = await saveRoleProvider(role, provider);
      setData((prev) => (prev ? { ...prev, role_providers: res.role_providers } : prev));
      setNotice(`Updated ${role} → ${provider}`);
    } catch (err: unknown) {
      setNotice(err instanceof Error ? err.message : "Failed to update role");
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div>
        <h1 className="text-lg font-semibold tracking-tight text-zinc-50">Settings</h1>
        <p className="mt-1 text-xs text-zinc-400">
          API keys are encrypted server-side with Fernet and never sent back to the browser.
        </p>
      </div>

      {notice && (
        <div className="rounded border border-emerald-500/40 bg-emerald-500/10 p-3 font-mono text-xs text-emerald-200">
          {notice}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded border border-[#23232a] bg-[#0f0f12] p-4">
          <div className="text-xs font-medium uppercase tracking-wider text-zinc-400">
            Encrypted API Keys
          </div>
          <form onSubmit={handleSaveSecret} className="mt-3 space-y-2.5 text-xs">
            <select
              value={secretKeyName}
              onChange={(e) => setSecretKeyName(e.target.value)}
              className="w-full rounded border border-[#23232a] bg-[#09090b] px-2.5 py-1.5 font-mono text-zinc-100"
            >
              {[
                "ALPACA_API_KEY",
                "ALPACA_SECRET_KEY",
                "CCXT_API_KEY",
                "CCXT_SECRET",
                "ANTHROPIC_API_KEY",
                "OPENAI_API_KEY",
                "GEMINI_API_KEY",
                "FRED_API_KEY",
              ].map((k) => (
                <option key={k} value={k}>
                  {k}
                </option>
              ))}
            </select>
            <input
              type="password"
              value={secretValue}
              onChange={(e) => setSecretValue(e.target.value)}
              placeholder="Paste key (encrypted on save, never returned)"
              className="w-full rounded border border-[#23232a] bg-[#09090b] px-2.5 py-1.5 font-mono text-zinc-100"
            />
            <button
              type="submit"
              className="rounded border border-emerald-500/50 bg-emerald-500/15 px-3 py-1.5 font-mono text-xs font-semibold text-emerald-200 hover:bg-emerald-500/25"
            >
              Encrypt &amp; Save
            </button>
          </form>

          {data && (
            <div className="mt-4 flex flex-wrap gap-1.5 border-t border-[#23232a] pt-3">
              {Object.entries(data.encrypted_keys).map(([key, configured]) => (
                <span
                  key={key}
                  className={`rounded border px-2 py-0.5 font-mono text-[10px] ${
                    configured
                      ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                      : "border-[#23232a] bg-zinc-900 text-zinc-500"
                  }`}
                >
                  {key}: {configured ? "set" : "empty"}
                </span>
              ))}
            </div>
          )}
        </div>

        <div className="rounded border border-[#23232a] bg-[#0f0f12] p-4">
          <div className="text-xs font-medium uppercase tracking-wider text-zinc-400">
            LLM Provider Per Role
          </div>
          <div className="mt-3 space-y-2 text-xs">
            {data ? (
              Object.entries(data.role_providers).map(([role, prov]) => (
                <div key={role} className="flex items-center justify-between gap-3">
                  <span className="font-mono text-zinc-300">{role}</span>
                  <select
                    value={prov}
                    onChange={(e) => handleRoleChange(role, e.target.value)}
                    className="rounded border border-[#23232a] bg-[#09090b] px-2 py-1 font-mono text-zinc-200"
                  >
                    {PROVIDERS.map((p) => (
                      <option key={p} value={p}>
                        {p}
                      </option>
                    ))}
                  </select>
                </div>
              ))
            ) : (
              <p className="text-zinc-500">Start the API service to edit role routing.</p>
            )}
          </div>
        </div>
      </div>

      <div className="rounded border border-[#23232a] bg-[#0f0f12] p-4 text-xs text-zinc-400">
        <div className="font-medium uppercase tracking-wider text-zinc-300">Auth Status</div>
        <p className="mt-1.5 font-mono">
          Single-user Argon2id + optional TOTP:{" "}
          <span className={data?.auth_enabled ? "text-emerald-300" : "text-amber-300"}>
            {data?.auth_enabled ? "ENABLED" : "DISABLED (set HELIX_AUTH_PASSWORD_HASH before exposing online)"}
          </span>
        </p>
      </div>
    </div>
  );
}
