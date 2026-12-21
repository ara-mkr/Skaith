"use client";

import { useEffect, useState } from "react";
import { ExternalLink, Lock, ShieldCheck, Smartphone } from "lucide-react";
import { InstallAppButton } from "@/components/InstallAppButton";
import {
  checkLiveGate,
  fetchFundingStatus,
  fetchSettings,
  saveRiskLimits,
  saveRoleProvider,
  saveSecretKey,
  type FundingStatus,
  type LiveGateResult,
  type RiskLimits,
  type SettingsPayload,
} from "@/lib/api";
import { cn } from "@/lib/format";

const PROVIDERS = ["ollama", "anthropic", "openai", "gemini"];
const SECRET_KEYS = [
  "ALPACA_API_KEY",
  "ALPACA_SECRET_KEY",
  "CCXT_API_KEY",
  "CCXT_SECRET",
  "ANTHROPIC_API_KEY",
  "OPENAI_API_KEY",
  "GEMINI_API_KEY",
  "FRED_API_KEY",
  "FINNHUB_API_KEY",
  "POLYGON_API_KEY",
  "TELEGRAM_BOT_TOKEN",
];

type SettingsTab = "keys" | "llm" | "risk" | "live" | "funding";

const LIVE_PHRASE = "I UNDERSTAND THIS USES REAL MONEY";

export default function SettingsPage() {
  const [tab, setTab] = useState<SettingsTab>("keys");
  const [data, setData] = useState<SettingsPayload | null>(null);
  const [notice, setNotice] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  // API keys
  const [secretKeyName, setSecretKeyName] = useState("ALPACA_API_KEY");
  const [secretValue, setSecretValue] = useState("");
  const [savingKey, setSavingKey] = useState(false);

  // Risk editor
  const [draftRisk, setDraftRisk] = useState<RiskLimits | null>(null);
  const [confirmLoosen, setConfirmLoosen] = useState(false);
  const [savingRisk, setSavingRisk] = useState(false);

  // 3-Gate live checker
  const [promoPassed, setPromoPassed] = useState(false);
  const [confirmPhrase, setConfirmPhrase] = useState("");
  const [liveResult, setLiveResult] = useState<LiveGateResult | null>(null);
  const [funding, setFunding] = useState<FundingStatus | null>(null);

  useEffect(() => {
    fetchSettings()
      .then((res) => {
        setData(res);
        setDraftRisk(res.risk_limits);
      })
      .catch(() => {});
    fetchFundingStatus()
      .then(setFunding)
      .catch(() => {});
  }, []);

  async function handleSaveSecret(e: React.FormEvent) {
    e.preventDefault();
    if (!secretValue.trim()) return;
    setSavingKey(true);
    setNotice(null);
    try {
      await saveSecretKey(secretKeyName, secretValue);
      setSecretValue("");
      const next = await fetchSettings();
      setData(next);
      setNotice({
        kind: "ok",
        text: `Encrypted and stored ${secretKeyName}. Value cleared from browser memory.`,
      });
    } catch (err: unknown) {
      setNotice({
        kind: "err",
        text: err instanceof Error ? err.message : "Failed to save key",
      });
    } finally {
      setSavingKey(false);
    }
  }

  async function handleRoleChange(role: string, provider: string) {
    setNotice(null);
    try {
      const res = await saveRoleProvider(role, provider);
      setData((prev) => (prev ? { ...prev, role_providers: res.role_providers } : prev));
      setNotice({ kind: "ok", text: `Updated ${role} → ${provider}.` });
    } catch (err: unknown) {
      setNotice({
        kind: "err",
        text: err instanceof Error ? err.message : "Failed to update role",
      });
    }
  }

  async function handleSaveRisk(e: React.FormEvent) {
    e.preventDefault();
    if (!draftRisk) return;
    setSavingRisk(true);
    setNotice(null);
    try {
      const res = await saveRiskLimits(draftRisk, confirmLoosen);
      setData((prev) => (prev ? { ...prev, risk_limits: res.risk_limits } : prev));
      setDraftRisk(res.risk_limits);
      setConfirmLoosen(false);
      setNotice({ kind: "ok", text: "Deterministic risk limits updated." });
    } catch (err: unknown) {
      setNotice({
        kind: "err",
        text: err instanceof Error ? err.message : "Failed to update risk limits",
      });
    } finally {
      setSavingRisk(false);
    }
  }

  async function handleLiveCheck(e: React.FormEvent) {
    e.preventDefault();
    setNotice(null);
    try {
      const res = await checkLiveGate(promoPassed, confirmPhrase);
      setLiveResult(res);
    } catch (err: unknown) {
      setNotice({
        kind: "err",
        text: err instanceof Error ? err.message : "Live gate check failed",
      });
    }
  }

  const isLoosening = Boolean(
    data &&
      draftRisk &&
      (draftRisk.max_position_pct > data.risk_limits.max_position_pct ||
        draftRisk.max_order_notional > data.risk_limits.max_order_notional ||
        draftRisk.max_gross_exposure_pct > data.risk_limits.max_gross_exposure_pct ||
        draftRisk.max_net_exposure_pct > data.risk_limits.max_net_exposure_pct ||
        draftRisk.max_leverage > data.risk_limits.max_leverage ||
        draftRisk.max_daily_loss_pct > data.risk_limits.max_daily_loss_pct ||
        draftRisk.max_drawdown_pct > data.risk_limits.max_drawdown_pct ||
        draftRisk.max_orders_per_minute > data.risk_limits.max_orders_per_minute)
  );

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4">
      <div>
        <h1 className="text-[16px] font-semibold tracking-tight text-[#F0F3FA]">
          Settings
        </h1>
        <p className="mt-0.5 text-[12px] text-[#787B86]">
          Fernet-encrypted secret vault, LLM provider routing, deterministic risk limits, and live gate verification.
        </p>
      </div>

      {/* Underline Tab Bar */}
      <div className="flex gap-1 border-b border-[#2A2E39]" role="tablist" aria-label="Settings tabs">
        {(
          [
            ["keys", "API Keys"],
            ["llm", "LLM Routing"],
            ["risk", "Risk Limits"],
            ["funding", "Funding & App"],
            ["live", "Auth & Live Gate"],
          ] as Array<[SettingsTab, string]>
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            onClick={() => {
              setTab(id);
              setNotice(null);
            }}
            className={cn(
              "hx-btn relative px-3 py-2 text-[12px] font-medium",
              tab === id
                ? "text-[#F0F3FA]"
                : "text-[#787B86] hover:text-[#D1D4DC]"
            )}
          >
            {label}
            {tab === id && (
              <span
                aria-hidden="true"
                className="absolute inset-x-0 bottom-0 h-[2px] bg-[#2962FF]"
              />
            )}
          </button>
        ))}
      </div>

      {notice && (
        <div
          role={notice.kind === "err" ? "alert" : "status"}
          className={cn(
            "rounded border px-3 py-2 font-mono text-[11px]",
            notice.kind === "ok"
              ? "border-[#089981]/40 bg-[#089981]/10 text-[#E6F7F4]"
              : "border-[#F23645]/40 bg-[#F23645]/10 text-[#F23645]"
          )}
        >
          {notice.text}
        </div>
      )}

      {tab === "keys" && (
        <div className="grid gap-4 lg:grid-cols-[400px_1fr]">
          <form
            onSubmit={handleSaveSecret}
            className="rounded border border-[#2A2E39] bg-[#161A25] p-4"
          >
            <div className="flex items-center gap-2 text-[12px] font-semibold text-[#F0F3FA]">
              <Lock className="h-3.5 w-3.5 text-[#787B86]" aria-hidden="true" />
              <span>Store Encrypted Key</span>
            </div>
            <p className="mt-1 text-[11px] text-[#787B86]">
              Encrypted server-side via Fernet; plaintext values are never sent back to the browser.
            </p>
            <div className="mt-3 space-y-3">
              <label className="block text-[11px] text-[#787B86]">
                Key Identifier
                <select
                  value={secretKeyName}
                  onChange={(e) => setSecretKeyName(e.target.value)}
                  className="mt-1 h-8 w-full rounded border border-[#363A45] bg-[#131722] px-2 font-mono text-[12px] text-[#F0F3FA]"
                >
                  {SECRET_KEYS.map((k) => (
                    <option key={k} value={k}>
                      {k}
                    </option>
                  ))}
                </select>
              </label>

              <label className="block text-[11px] text-[#787B86]">
                Secret Value
                <input
                  type="password"
                  autoComplete="off"
                  value={secretValue}
                  onChange={(e) => setSecretValue(e.target.value)}
                  placeholder="Paste API key…"
                  className="hx-input mt-1 h-8 w-full rounded border border-[#363A45] bg-[#131722] px-2.5 font-mono text-[12px] text-[#F0F3FA] placeholder-[#787B86] focus:border-[#2962FF]"
                />
              </label>

              <button
                type="submit"
                disabled={savingKey || !secretValue.trim()}
                className="hx-btn h-8 w-full rounded bg-[#2962FF] px-3 text-[12px] font-medium text-white hover:bg-[#1E53E5] disabled:opacity-50"
              >
                {savingKey ? "Encrypting…" : "Encrypt & Save"}
              </button>
            </div>
          </form>

          <section className="overflow-hidden rounded border border-[#2A2E39] bg-[#161A25]">
            <div className="border-b border-[#2A2E39] px-4 py-2.5 text-[11px] font-semibold uppercase tracking-wider text-[#B2B5BE]">
              Vault Status
            </div>
            <table className="w-full text-left font-mono text-[11px]">
              <thead className="border-b border-[#2A2E39] bg-[#131722] text-[10px] uppercase tracking-wider text-[#787B86]">
                <tr>
                  <th className="px-4 py-2 font-medium">Variable</th>
                  <th className="px-4 py-2 text-right font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#2A2E39]/60">
                {data ? (
                  Object.entries(data.encrypted_keys).map(([k, configured]) => (
                    <tr key={k} className="hx-row hover:bg-[#1E222D]">
                      <td className="px-4 py-2 text-[#D1D4DC]">{k}</td>
                      <td className="px-4 py-2 text-right">
                        <span
                          className={cn(
                            "inline-flex items-center gap-1.5",
                            configured ? "text-[#089981]" : "text-[#787B86]"
                          )}
                        >
                          <span
                            className={cn(
                              "h-1.5 w-1.5 rounded-full",
                              configured ? "bg-[#089981]" : "bg-[#363A45]"
                            )}
                            aria-hidden="true"
                          />
                          {configured ? "CONFIGURED" : "EMPTY"}
                        </span>
                      </td>
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan={2} className="px-4 py-6 text-center font-sans text-[#787B86]">
                      Connect to the FastAPI backend to inspect vault flags.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </section>
        </div>
      )}

      {tab === "llm" && (
        <section className="overflow-hidden rounded border border-[#2A2E39] bg-[#161A25]">
          <div className="border-b border-[#2A2E39] px-4 py-2.5">
            <h2 className="text-[11px] font-semibold uppercase tracking-wider text-[#B2B5BE]">
              Provider Per Analyst Role
            </h2>
            <p className="mt-0.5 text-[11px] text-[#787B86]">
              Switch providers live without restarting. Note: Claude Pro / ChatGPT Plus / Gemini
              consumer subscriptions do not include API access; Ollama runs free locally.
            </p>
          </div>
          <div className="divide-y divide-[#2A2E39]/60">
            {data ? (
              Object.entries(data.role_providers).map(([role, prov]) => (
                <div
                  key={role}
                  className="hx-row flex items-center justify-between gap-4 px-4 py-3 hover:bg-[#1E222D]"
                >
                  <span className="font-mono text-[12px] text-[#F0F3FA]">{role}</span>
                  <select
                    aria-label={`Provider for ${role}`}
                    value={prov}
                    onChange={(e) => void handleRoleChange(role, e.target.value)}
                    className="h-8 w-40 rounded border border-[#363A45] bg-[#131722] px-2.5 font-mono text-[12px] text-[#F0F3FA]"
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
              <div className="p-6 text-center text-[12px] text-[#787B86]">
                Connect to the FastAPI backend to edit role routing.
              </div>
            )}
          </div>
        </section>
      )}

      {tab === "risk" && (
        <form
          onSubmit={handleSaveRisk}
          className="rounded border border-[#2A2E39] bg-[#161A25] p-4"
        >
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-[#2A2E39] pb-3">
            <div>
              <h2 className="text-[12px] font-semibold text-[#F0F3FA]">
                Deterministic Risk Limits
              </h2>
              <p className="text-[11px] text-[#787B86]">
                Hard pre-trade caps enforced outside any LLM or strategy. Loosening requires explicit confirmation.
              </p>
            </div>
            <div className="flex items-center gap-2">
              {data && (
                <button
                  type="button"
                  onClick={() => {
                    setDraftRisk(data.risk_limits);
                    setConfirmLoosen(false);
                  }}
                  className="hx-btn h-8 rounded border border-[#363A45] bg-transparent px-3 text-[12px] font-medium text-[#D1D4DC] hover:bg-[#2A2E39]"
                >
                  Reset Draft
                </button>
              )}
              <button
                type="submit"
                disabled={savingRisk || !draftRisk || (isLoosening && !confirmLoosen)}
                className="hx-btn h-8 rounded bg-[#2962FF] px-3 text-[12px] font-medium text-white hover:bg-[#1E53E5] disabled:opacity-50"
              >
                {savingRisk ? "Saving…" : "Save Limits"}
              </button>
            </div>
          </div>

          {draftRisk ? (
            <>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {(
                  [
                    ["max_position_pct", "Max Position % (0–1)", "0.01"],
                    ["max_order_notional", "Max Order Notional ($)", "100"],
                    ["max_gross_exposure_pct", "Max Gross Exposure (ratio)", "0.05"],
                    ["max_net_exposure_pct", "Max Net Exposure (ratio)", "0.05"],
                    ["max_leverage", "Max Leverage (x)", "0.05"],
                    ["max_daily_loss_pct", "Max Daily Loss % (0–1)", "0.005"],
                    ["max_drawdown_pct", "Max Drawdown Kill % (0–1)", "0.01"],
                    ["max_orders_per_minute", "Max Orders / Minute", "1"],
                  ] as Array<[keyof RiskLimits, string, string]>
                ).map(([field, label, step]) => (
                  <label key={field} className="block text-[11px] text-[#787B86]">
                    {label}
                    <input
                      type="number"
                      step={step}
                      value={String(draftRisk[field])}
                      onChange={(e) =>
                        setDraftRisk((prev) =>
                          prev ? { ...prev, [field]: Number(e.target.value) } : prev
                        )
                      }
                      className="hx-input mt-1 h-8 w-full rounded border border-[#363A45] bg-[#131722] px-2.5 font-mono text-[12px] tabular-nums text-[#F0F3FA] focus:border-[#2962FF]"
                    />
                  </label>
                ))}
              </div>

              {isLoosening && (
                <label className="mt-4 flex cursor-pointer items-center gap-2.5 rounded border border-[#D97706]/50 bg-[#D97706]/10 px-3 py-2 text-[12px] text-[#FBBF24]">
                  <input
                    type="checkbox"
                    checked={confirmLoosen}
                    onChange={(e) => setConfirmLoosen(e.target.checked)}
                    className="h-3.5 w-3.5 accent-[#D97706]"
                  />
                  <span>
                    One or more limits are being loosened. Check to confirm (
                    <code className="font-mono text-[11px]">confirm_loosen=true</code>).
                  </span>
                </label>
              )}
            </>
          ) : (
            <p className="text-[12px] text-[#787B86]">
              Connect to the FastAPI backend to edit risk limits.
            </p>
          )}
        </form>
      )}

      {tab === "funding" && (
        <div className="grid gap-4 lg:grid-cols-2">
          <section className="rounded border border-[#2A2E39] bg-[#161A25] p-4">
            <h2 className="text-[12px] font-semibold text-[#F0F3FA]">
              Zero-Custody Brokerage Funding
            </h2>
            <p className="mt-1 text-[11px] leading-relaxed text-[#787B86]">
              Helix Quant never holds deposits or card/bank details. Fund your account directly at a
              regulated broker and connect a <strong className="text-[#D1D4DC]">trade-only</strong>{" "}
              API key with withdrawals disabled.
            </p>
            <div className="mt-3 space-y-2.5">
              {(funding?.brokers ?? []).map((b) => (
                <div
                  key={b.id}
                  className="rounded border border-[#2A2E39] bg-[#131722] p-3 text-[12px]"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-[#F0F3FA]">{b.name}</span>
                    <span
                      className={cn(
                        "font-mono text-[10px]",
                        b.configured ? "text-[#089981]" : "text-[#787B86]"
                      )}
                    >
                      {b.configured ? "CONNECTED" : "KEY NOT SET"}
                    </span>
                  </div>
                  <div className="mt-1 text-[11px] text-[#787B86]">{b.funding_method}</div>
                  <a
                    href={b.funding_url}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-2 inline-flex items-center gap-1 font-mono text-[11px] text-[#2962FF] hover:underline"
                  >
                    Open official broker dashboard
                    <ExternalLink className="h-3 w-3" aria-hidden="true" />
                  </a>
                </div>
              ))}
            </div>
            <ul className="mt-3 space-y-1.5 border-t border-[#2A2E39] pt-3 text-[11px] text-[#B2B5BE]">
              {(funding?.security_checklist ?? []).map((item) => (
                <li key={item}>· {item}</li>
              ))}
            </ul>
          </section>

          <section className="rounded border border-[#2A2E39] bg-[#161A25] p-4">
            <div className="flex items-center gap-2 text-[12px] font-semibold text-[#F0F3FA]">
              <Smartphone className="h-4 w-4 text-[#2962FF]" aria-hidden="true" />
              <span>Install Desktop App</span>
            </div>
            <p className="mt-1 text-[11px] leading-relaxed text-[#787B86]">
              Run Helix Quant as a standalone desktop app window (PWA service worker enabled) with no browser tabs or clutter.
            </p>
            <div className="mt-3">
              <InstallAppButton />
            </div>
            <div className="mt-4 space-y-1.5 border-t border-[#2A2E39] pt-3 font-mono text-[11px] text-[#B2B5BE]">
              <div className="text-[10px] font-sans font-semibold uppercase tracking-wider text-[#787B86]">
                Included Native Launchers
              </div>
              <div>macOS: <span className="text-[#F0F3FA]">desktop/launch-macos.command</span></div>
              <div>Windows: <span className="text-[#F0F3FA]">desktop/launch-windows.bat</span></div>
              <div>Linux: <span className="text-[#F0F3FA]">desktop/launch-linux.sh</span></div>
            </div>
            <div className="mt-4 rounded border border-[#2A2E39] bg-[#131722] p-3 text-[11px] text-[#787B86]">
              Security hardening scripts for VPS deployments live in{" "}
              <code className="font-mono text-[#D1D4DC]">deploy/firewall-ufw.sh</code>,{" "}
              <code className="font-mono text-[#D1D4DC]">deploy/fail2ban-helix.conf</code>, and{" "}
              <code className="font-mono text-[#D1D4DC]">docs/SECURITY.md</code>.
            </div>
          </section>
        </div>
      )}

      {tab === "live" && (
        <div className="grid gap-4 lg:grid-cols-2">
          <section className="rounded border border-[#2A2E39] bg-[#161A25] p-4">
            <div className="flex items-center gap-2 text-[12px] font-semibold text-[#F0F3FA]">
              <ShieldCheck className="h-4 w-4 text-[#089981]" aria-hidden="true" />
              <span>Dashboard Auth Status</span>
            </div>
            <p className="mt-2 font-mono text-[12px]">
              Argon2id + optional TOTP:{" "}
              <span className={data?.auth_enabled ? "text-[#089981]" : "text-[#D97706]"}>
                {data?.auth_enabled ? "ENABLED" : "DISABLED"}
              </span>
            </p>
            <p className="mt-2 text-[11px] leading-relaxed text-[#787B86]">
              Set <code className="font-mono text-[#D1D4DC]">HELIX_AUTH_PASSWORD_HASH</code> (and
              optional <code className="font-mono text-[#D1D4DC]">HELIX_AUTH_TOTP_SECRET</code>)
              before exposing the dashboard outside localhost or Tailscale.
            </p>
          </section>

          <form
            onSubmit={handleLiveCheck}
            className="rounded border border-[#2A2E39] bg-[#161A25] p-4"
          >
            <h2 className="text-[12px] font-semibold text-[#F0F3FA]">
              3-Gate Live Mode Lock Verifier
            </h2>
            <p className="mt-1 text-[11px] text-[#787B86]">
              Live trading stays locked to paper unless <code className="font-mono text-[#D1D4DC]">HELIX_MODE=live</code>,
              promotion passes, and the exact phrase below is entered.
            </p>

            <div className="mt-3 space-y-3">
              <label className="flex cursor-pointer items-center gap-2 text-[12px] text-[#D1D4DC]">
                <input
                  type="checkbox"
                  checked={promoPassed}
                  onChange={(e) => setPromoPassed(e.target.checked)}
                  className="h-3.5 w-3.5 accent-[#2962FF]"
                />
                <span>Promotion gate passed</span>
              </label>

              <label className="block text-[11px] text-[#787B86]">
                Confirmation Phrase
                <input
                  type="text"
                  autoComplete="off"
                  spellCheck={false}
                  value={confirmPhrase}
                  onChange={(e) => setConfirmPhrase(e.target.value)}
                  placeholder={LIVE_PHRASE}
                  className="hx-input mt-1 h-8 w-full rounded border border-[#363A45] bg-[#131722] px-2.5 font-mono text-[11px] text-[#F0F3FA] placeholder-[#787B86] focus:border-[#2962FF]"
                />
              </label>

              <button
                type="submit"
                className="hx-btn h-8 rounded border border-[#363A45] bg-[#1E222D] px-3 text-[12px] font-medium text-[#F0F3FA] hover:bg-[#2A2E39]"
              >
                Verify Gate
              </button>
            </div>

            {liveResult && (
              <div className="mt-3 rounded border border-[#2A2E39] bg-[#131722] p-3 font-mono text-[11px]">
                <div className="flex justify-between">
                  <span className="text-[#787B86]">Effective Mode</span>
                  <span
                    className={cn(
                      "font-semibold uppercase",
                      liveResult.allowed ? "text-[#F23645]" : "text-[#089981]"
                    )}
                  >
                    {liveResult.effective_mode} ({liveResult.allowed ? "LIVE UNLOCKED" : "PAPER LOCKED"})
                  </span>
                </div>
                {liveResult.reasons && liveResult.reasons.length > 0 && (
                  <ul className="mt-2 space-y-1 text-[10px] text-[#B2B5BE]">
                    {liveResult.reasons.map((r) => (
                      <li key={r}>· {r}</li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </form>
        </div>
      )}
    </div>
  );
}
