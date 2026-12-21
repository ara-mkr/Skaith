"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Keyboard, Search, ShieldAlert, ShieldCheck, X } from "lucide-react";
import { BrandMark } from "@/components/BrandMark";
import {
  fetchHealth,
  fetchRiskStatus,
  resetKillSwitch,
  triggerKillSwitch,
  type KillSwitchState,
} from "@/lib/api";
import { cn } from "@/lib/format";

interface TopBarProps {
  onOpenPalette: () => void;
  onOpenShortcuts: () => void;
}

export function TopBar({ onOpenPalette, onOpenShortcuts }: TopBarProps) {
  const [mode, setMode] = useState<"paper" | "live">("paper");
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [version, setVersion] = useState<string>("");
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
    let active = true;
    const poll = () => {
      fetchHealth()
        .then((h) => {
          if (!active) return;
          setMode(h.mode);
          setVersion(h.version);
          setApiOnline(true);
        })
        .catch(() => {
          if (!active) return;
          setApiOnline(false);
        });
      fetchRiskStatus()
        .then((ks) => {
          if (!active) return;
          setKillState(ks);
        })
        .catch(() => {});
    };
    poll();
    const id = window.setInterval(poll, 15_000);
    return () => {
      active = false;
      window.clearInterval(id);
    };
  }, []);

  useEffect(() => {
    if (!modalOpen) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setModalOpen(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [modalOpen]);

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
      <header className="flex h-10 shrink-0 items-center justify-between border-b border-[#2A2E39] bg-[#131722] px-3">
        <div className="flex min-w-0 items-center gap-3">
          <Link
            href="/"
            className="flex shrink-0 items-center gap-2 rounded py-0.5 pr-1 text-[#F0F3FA]"
          >
            <BrandMark size={20} />
            <span className="text-[13px] font-semibold tracking-tight whitespace-nowrap">
              Helix Quant
            </span>
          </Link>

          <span className="h-4 w-px bg-[#2A2E39]" aria-hidden="true" />

          <button
            type="button"
            onClick={onOpenPalette}
            aria-label="Open symbol and command search"
            className="hx-btn flex h-7 w-44 items-center justify-between gap-2 rounded border border-[#2A2E39] bg-[#161A25] px-2.5 text-[12px] text-[#787B86] hover:border-[#363A45] hover:bg-[#1E222D] hover:text-[#D1D4DC] sm:w-64"
          >
            <span className="flex min-w-0 items-center gap-1.5">
              <Search className="h-3.5 w-3.5 shrink-0" strokeWidth={1.6} aria-hidden="true" />
              <span className="truncate">Search symbols or commands…</span>
            </span>
            <kbd className="hidden shrink-0 rounded border border-[#2A2E39] bg-[#131722] px-1 py-px font-mono text-[10px] text-[#787B86] sm:inline">
              ⌘&nbsp;K
            </kbd>
          </button>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <div
            className="hidden items-center gap-1.5 rounded px-2 py-0.5 text-[11px] text-[#787B86] md:flex"
            title={apiOnline === false ? "API offline" : "FastAPI connection status"}
          >
            <span
              className={cn(
                "h-1.5 w-1.5 rounded-full",
                apiOnline === true
                  ? "bg-[#089981]"
                  : apiOnline === false
                    ? "bg-[#F23645]"
                    : "bg-[#787B86]"
              )}
              aria-hidden="true"
            />
            <span className="font-mono text-[10px] uppercase tracking-wider text-[#B2B5BE]">
              {apiOnline === true
                ? `API${version ? ` v${version}` : ""}`
                : apiOnline === false
                  ? "API OFFLINE"
                  : "CONNECTING"}
            </span>
          </div>

          <span className="hidden h-4 w-px bg-[#2A2E39] md:inline-block" aria-hidden="true" />

          <span
            className={cn(
              "inline-flex items-center gap-1.5 rounded border px-2 py-0.5 font-mono text-[10px] font-semibold tracking-wider whitespace-nowrap",
              mode === "live"
                ? "border-[#F23645]/60 bg-[#F23645]/10 text-[#F23645]"
                : "border-[#2A2E39] bg-[#161A25] text-[#D1D4DC]"
            )}
          >
            <span
              className={cn(
                "h-1.5 w-1.5 rounded-full",
                mode === "live" ? "bg-[#F23645]" : "bg-[#089981]"
              )}
              aria-hidden="true"
            />
            {mode.toUpperCase()}
          </span>

          {killState.halted ? (
            <span className="inline-flex items-center gap-1 rounded border border-[#F23645]/60 bg-[#F23645]/15 px-2 py-0.5 font-mono text-[10px] font-semibold tracking-wider text-[#F23645] whitespace-nowrap">
              <ShieldAlert className="h-3 w-3" strokeWidth={1.75} aria-hidden="true" />
              HALTED
            </span>
          ) : (
            <span className="hidden items-center gap-1 text-[11px] text-[#787B86] lg:inline-flex whitespace-nowrap">
              <ShieldCheck className="h-3.5 w-3.5 text-[#089981]" strokeWidth={1.6} aria-hidden="true" />
              Risk active
            </span>
          )}

          <button
            type="button"
            onClick={onOpenShortcuts}
            aria-label="Keyboard shortcuts"
            title="Keyboard shortcuts (?)"
            className="hx-btn hidden h-7 w-7 items-center justify-center rounded border border-[#2A2E39] bg-[#161A25] text-[#787B86] hover:border-[#363A45] hover:bg-[#1E222D] hover:text-[#F0F3FA] sm:inline-flex"
          >
            <Keyboard className="h-3.5 w-3.5" strokeWidth={1.6} aria-hidden="true" />
          </button>

          <button
            type="button"
            onClick={() => {
              setError(null);
              setModalOpen(true);
            }}
            className={cn(
              "hx-btn inline-flex h-7 items-center rounded border px-2.5 font-mono text-[10px] font-semibold tracking-wider whitespace-nowrap",
              killState.halted
                ? "border-[#D97706]/70 bg-[#D97706]/15 text-[#FBBF24] hover:bg-[#D97706]/25"
                : "border-[#363A45] bg-[#161A25] text-[#F23645] hover:border-[#F23645] hover:bg-[#F23645] hover:text-white"
            )}
          >
            {killState.halted ? "RESET KILL SWITCH" : "KILL SWITCH"}
          </button>
        </div>
      </header>

      {modalOpen && (
        <div
          className="hx-fade-in fixed inset-0 z-50 flex items-center justify-center bg-black/65 p-4 overscroll-contain"
          role="dialog"
          aria-modal="true"
          aria-label="Kill Switch Control"
          onClick={(e) => {
            if (e.target === e.currentTarget) setModalOpen(false);
          }}
        >
          <div className="hx-dialog-in w-full max-w-md rounded-md border border-[#363A45] bg-[#1E222D]">
            <div className="flex items-center justify-between border-b border-[#2A2E39] px-4 py-3">
              <div className="flex items-center gap-2">
                <ShieldAlert
                  className={cn(
                    "h-4 w-4",
                    killState.halted ? "text-[#FBBF24]" : "text-[#F23645]"
                  )}
                  strokeWidth={1.75}
                  aria-hidden="true"
                />
                <h2 className="text-[13px] font-semibold text-[#F0F3FA]">
                  {killState.halted ? "Reset Kill Switch" : "Emergency Kill Switch"}
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                aria-label="Close dialog"
                className="hx-btn rounded p-1 text-[#787B86] hover:bg-[#2A2E39] hover:text-[#F0F3FA]"
              >
                <X className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
              </button>
            </div>

            <div className="p-4">
              {killState.halted ? (
                <div className="space-y-3 text-[12px] text-[#D1D4DC]">
                  <p className="leading-relaxed">
                    Trading is currently halted
                    {killState.reason ? ` (${killState.reason})` : ""}. Type{" "}
                    <code className="rounded bg-[#131722] px-1.5 py-0.5 font-mono text-[11px] text-[#F0F3FA]">
                      RESET
                    </code>{" "}
                    to clear the persistent halt flag.
                  </p>
                  <div>
                    <label
                      htmlFor="kill-reset-input"
                      className="mb-1 block text-[11px] font-medium text-[#787B86]"
                    >
                      Confirmation phrase
                    </label>
                    <input
                      id="kill-reset-input"
                      name="reset_confirmation"
                      type="text"
                      autoComplete="off"
                      spellCheck={false}
                      value={resetText}
                      onChange={(e) => setResetText(e.target.value)}
                      placeholder="Type RESET…"
                      className="hx-input w-full rounded border border-[#363A45] bg-[#131722] px-3 py-2 font-mono text-[12px] text-[#F0F3FA] placeholder-[#787B86] focus:border-[#2962FF]"
                    />
                  </div>
                </div>
              ) : (
                <div className="space-y-3 text-[12px] text-[#D1D4DC]">
                  <p className="leading-relaxed text-[#B2B5BE]">
                    Cancels all open orders and writes a persistent{" "}
                    <span className="font-mono text-[#F0F3FA]">HALT</span> flag that survives
                    process restarts until manually reset.
                  </p>
                  <label className="flex cursor-pointer items-center gap-2.5 rounded border border-[#2A2E39] bg-[#161A25] px-3 py-2 text-[12px] text-[#D1D4DC] hover:border-[#363A45]">
                    <input
                      type="checkbox"
                      checked={flatten}
                      onChange={(e) => setFlatten(e.target.checked)}
                      className="h-3.5 w-3.5 rounded border-[#363A45] bg-[#131722] accent-[#F23645]"
                    />
                    <span>Also flatten all open positions</span>
                  </label>
                </div>
              )}

              {error && (
                <p
                  role="alert"
                  className="mt-3 rounded border border-[#F23645]/40 bg-[#F23645]/10 px-3 py-2 font-mono text-[11px] text-[#F23645]"
                >
                  {error}
                </p>
              )}
            </div>

            <div className="flex items-center justify-end gap-2 border-t border-[#2A2E39] px-4 py-3">
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="hx-btn h-8 rounded border border-[#363A45] bg-transparent px-3 text-[12px] font-medium text-[#D1D4DC] hover:bg-[#2A2E39]"
              >
                Cancel
              </button>
              {killState.halted ? (
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleReset}
                  className="hx-btn h-8 rounded bg-[#D97706] px-3 text-[12px] font-semibold text-white hover:bg-[#B45309] disabled:opacity-50"
                >
                  {busy ? "Resetting…" : "Confirm Reset"}
                </button>
              ) : (
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleKill}
                  className="hx-btn h-8 rounded bg-[#F23645] px-3 text-[12px] font-semibold text-white hover:bg-[#DC2636] disabled:opacity-50"
                >
                  {busy ? "Halting…" : "Confirm Halt"}
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
