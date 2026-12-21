"use client";

import { useEffect, useState } from "react";
import {
  fetchHealth,
  fetchRiskStatus,
  resetKillSwitch,
  triggerKillSwitch,
  type KillSwitchState,
} from "@/lib/api";

export function TopBar() {
  const [mode, setMode] = useState<"paper" | "live">("paper");
  const [killState, setKillState] = useState<KillSwitchState>({
    halted: false,
    reason: "",
    triggered_at: null,
    reset_at: null,
  });
  const [modalOpen, setModalOpen] = useState(false);
  const [flatten, setFlatten] = useState(false);
  const [resetText, setResetText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    fetchHealth()
      .then((h) => setMode(h.mode))
      .catch(() => {});
    fetchRiskStatus()
      .then(setKillState)
      .catch(() => {});
  }, []);

  async function handleKill() {
    setBusy(true);
    setError(null);
    try {
      await triggerKillSwitch("dashboard_kill_switch", flatten);
      const next = await fetchRiskStatus();
      setKillState(next);
      setModalOpen(false);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to trigger kill switch");
    } finally {
      setBusy(false);
    }
  }

  async function handleReset() {
    setBusy(true);
    setError(null);
    try {
      const next = await resetKillSwitch(resetText);
      setKillState(next);
      setResetText("");
      setModalOpen(false);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to reset kill switch");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <header className="flex h-12 shrink-0 items-center justify-between border-b border-[#23232a] bg-[#0f0f12] px-5">
        <div className="flex items-center gap-3">
          <span
            className={`rounded border px-2 py-0.5 font-mono text-[10px] font-semibold tracking-wider ${
              mode === "live"
                ? "border-rose-500/50 bg-rose-500/15 text-rose-300"
                : "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
            }`}
          >
            {mode.toUpperCase()}
          </span>
          {killState.halted ? (
            <span className="rounded border border-rose-500/60 bg-rose-500/20 px-2 py-0.5 font-mono text-[10px] font-semibold text-rose-200">
              HALTED
            </span>
          ) : (
            <span className="text-xs text-zinc-400">
              Deterministic risk engine active · live locked behind Phase 9 gate
            </span>
          )}
        </div>

        <button
          type="button"
          onClick={() => {
            setError(null);
            setModalOpen(true);
          }}
          className={`rounded border px-3 py-1 font-mono text-[10px] font-semibold tracking-wider transition-colors ${
            killState.halted
              ? "border-amber-500/50 bg-amber-500/15 text-amber-200 hover:bg-amber-500/25"
              : "border-rose-500/50 bg-rose-500/15 text-rose-200 hover:bg-rose-500/25"
          }`}
        >
          {killState.halted ? "RESET KILL SWITCH" : "KILL SWITCH"}
        </button>
      </header>

      {modalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
          role="dialog"
          aria-modal="true"
          aria-label="Kill Switch Control"
        >
          <div className="w-full max-w-md rounded border border-[#2c2c35] bg-[#0f0f12] p-5 shadow-xl">
            <h2 className="text-sm font-semibold text-zinc-100">
              {killState.halted ? "Reset Kill Switch" : "Trigger Emergency Kill Switch"}
            </h2>
            {killState.halted ? (
              <div className="mt-3 space-y-3 text-xs text-zinc-300">
                <p>
                  System is currently halted ({killState.reason || "manual"}). Type{" "}
                  <code className="font-mono text-amber-300">RESET</code> to resume.
                </p>
                <input
                  type="text"
                  value={resetText}
                  onChange={(e) => setResetText(e.target.value)}
                  placeholder="Type RESET"
                  className="w-full rounded border border-[#2c2c35] bg-[#09090b] px-3 py-2 font-mono text-xs text-zinc-100 focus:border-amber-500 focus:outline-none"
                />
              </div>
            ) : (
              <div className="mt-3 space-y-3 text-xs text-zinc-300">
                <p>
                  Cancels all open orders and writes a persistent HALT flag surviving restarts.
                </p>
                <label className="flex items-center gap-2 text-zinc-400">
                  <input
                    type="checkbox"
                    checked={flatten}
                    onChange={(e) => setFlatten(e.target.checked)}
                    className="rounded border-zinc-700 bg-zinc-900"
                  />
                  Also flatten all open positions
                </label>
              </div>
            )}
            {error && <p className="mt-3 font-mono text-[11px] text-rose-400">{error}</p>}
            <div className="mt-4 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="rounded border border-[#2c2c35] px-3 py-1.5 text-xs text-zinc-300 hover:bg-zinc-800"
              >
                Cancel
              </button>
              {killState.halted ? (
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleReset}
                  className="rounded border border-amber-500/50 bg-amber-500/20 px-3 py-1.5 text-xs font-semibold text-amber-200 hover:bg-amber-500/30 disabled:opacity-50"
                >
                  {busy ? "Resetting..." : "Confirm Reset"}
                </button>
              ) : (
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleKill}
                  className="rounded border border-rose-500/60 bg-rose-600/30 px-3 py-1.5 text-xs font-semibold text-rose-100 hover:bg-rose-600/40 disabled:opacity-50"
                >
                  {busy ? "Halting..." : "Confirm Halt"}
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
