"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Banknote,
  Pause,
  Play,
  Plus,
  RotateCcw,
  Trash2,
  X,
} from "lucide-react";
import { EquityCurveChart } from "@/components/EquityCurveChart";
import { Sparkline } from "@/components/Sparkline";
import { useToast } from "@/components/ToastProvider";
import {
  createSpace,
  deleteSpace,
  fetchSpaces,
  liquidateSpace,
  resetSpace,
  stepSpace,
  toggleSpaceStatus,
  transferSpaceCapital,
  type QuantSpace,
  type RiskProfile,
  type SpaceStatus,
} from "@/lib/api";
import { cn, fmtCurrency, fmtPrice, fmtSignedCurrency, fmtTimestamp } from "@/lib/format";

type DetailTab = "positions" | "trades" | "postmortems" | "alerts";

const TEMPLATES = [
  {
    label: "ETF Trend ($1,000)",
    name: "ETF Trend Sleeve",
    symbols: "SPY, QQQ, TLT",
    strategy_id: "ts_momentum",
    starting_capital: "1000",
    risk_profile: "balanced" as RiskProfile,
    max_loss_streak: "3",
    max_drawdown_pct: "12",
  },
  {
    label: "Crypto Momentum ($500)",
    name: "Crypto Sleeve",
    symbols: "BTC/USD, ETH/USD",
    strategy_id: "crypto_momentum_carry",
    starting_capital: "500",
    risk_profile: "aggressive" as RiskProfile,
    max_loss_streak: "3",
    max_drawdown_pct: "18",
  },
  {
    label: "Mean Reversion ($2,500)",
    name: "RSI Reversion Sleeve",
    symbols: "AAPL, MSFT, NVDA",
    strategy_id: "mean_reversion_rsi2",
    starting_capital: "2500",
    risk_profile: "conservative" as RiskProfile,
    max_loss_streak: "3",
    max_drawdown_pct: "8",
  },
];

function statusBadgeCls(status: SpaceStatus): string {
  if (status === "running") return "border-[#089981]/50 bg-[#089981]/10 text-[#089981]";
  if (status === "cooldown") return "border-[#D97706]/50 bg-[#D97706]/10 text-[#FBBF24]";
  if (status === "depleted") return "border-[#F23645]/50 bg-[#F23645]/10 text-[#F23645]";
  return "border-[#363A45] bg-[#131722] text-[#B2B5BE]";
}

export default function SpacesPage() {
  const toast = useToast();
  const [spaces, setSpaces] = useState<QuantSpace[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detailTab, setDetailTab] = useState<DetailTab>("positions");
  const [autoStep, setAutoStep] = useState(false);
  const [busy, setBusy] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [transferAmt, setTransferAmt] = useState("250");

  // Create form
  const [name, setName] = useState("ETF Trend Sleeve");
  const [symbols, setSymbols] = useState("SPY, QQQ");
  const [strategyId, setStrategyId] = useState("ts_momentum");
  const [capital, setCapital] = useState("1000");
  const [riskProfile, setRiskProfile] = useState<RiskProfile>("balanced");
  const [maxLossStreak, setMaxLossStreak] = useState("3");
  const [maxDdPct, setMaxDdPct] = useState("12");
  const [floorPct, setFloorPct] = useState("25");
  const [formErr, setFormErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await fetchSpaces();
      setSpaces(res.spaces);
      setSelectedId((prev) =>
        prev && res.spaces.some((s) => s.id === prev) ? prev : res.spaces[0]?.id ?? null
      );
    } catch {
      // ignore offline on initial mount
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const active = spaces.find((s) => s.id === selectedId) ?? spaces[0] ?? null;

  const replaceSpace = useCallback((updated: QuantSpace) => {
    setSpaces((prev) => prev.map((s) => (s.id === updated.id ? updated : s)));
  }, []);

  // Optional auto-step loop while watching the active space
  useEffect(() => {
    if (!autoStep || !active || active.status !== "running") return;
    const id = window.setInterval(() => {
      stepSpace(active.id, 1)
        .then((next) => {
          replaceSpace(next);
          if (next.status === "cooldown" || next.status === "depleted") {
            setAutoStep(false);
            toast.push(
              `${next.name} auto-paused (${next.cooldown_reason}) — post-mortem ready`,
              "error"
            );
          }
        })
        .catch(() => setAutoStep(false));
    }, 2200);
    return () => window.clearInterval(id);
  }, [active, autoStep, replaceSpace, toast]);

  useEffect(() => {
    if (!modalOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setModalOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [modalOpen]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setFormErr(null);
    const parsedSymbols = symbols
      .split(",")
      .map((s) => s.trim().toUpperCase())
      .filter(Boolean);
    if (!name.trim() || parsedSymbols.length === 0) {
      setFormErr("Provide a space name and at least one symbol.");
      return;
    }
    setBusy(true);
    try {
      const created = await createSpace({
        name: name.trim(),
        symbols: parsedSymbols,
        strategy_id: strategyId,
        starting_capital: Number(capital) || 1000,
        risk_profile: riskProfile,
        max_loss_streak: Number(maxLossStreak) || 3,
        max_drawdown_pct: (Number(maxDdPct) || 12) / 100,
        min_equity_floor_pct: (Number(floorPct) || 25) / 100,
      });
      setSpaces((prev) => [created, ...prev]);
      setSelectedId(created.id);
      setModalOpen(false);
      toast.push(`Created paper space “${created.name}”`, "success");
    } catch (err: unknown) {
      setFormErr(err instanceof Error ? err.message : "Failed to create space");
    } finally {
      setBusy(false);
    }
  }

  async function handleStep(count: number) {
    if (!active) return;
    setBusy(true);
    try {
      const next = await stepSpace(active.id, count);
      replaceSpace(next);
      if (next.status === "cooldown" || next.status === "depleted") {
        setAutoStep(false);
        setDetailTab("postmortems");
        toast.push(
          `${next.name} auto-paused (${next.cooldown_reason}) — liquidated to cash`,
          "error"
        );
      } else {
        toast.push(`Executed ${count} cycle(s) on ${next.name}`, "info");
      }
    } catch (err: unknown) {
      toast.push(err instanceof Error ? err.message : "Step failed", "error");
    } finally {
      setBusy(false);
    }
  }

  async function handleToggle() {
    if (!active) return;
    setBusy(true);
    try {
      const desired = active.status === "running" ? "paused" : "running";
      const next = await toggleSpaceStatus(active.id, desired);
      replaceSpace(next);
      if (desired === "paused") setAutoStep(false);
      toast.push(`${next.name} → ${next.status.toUpperCase()}`, "info");
    } catch (err: unknown) {
      toast.push(err instanceof Error ? err.message : "Action blocked", "error");
    } finally {
      setBusy(false);
    }
  }

  async function handleLiquidate() {
    if (!active) return;
    setBusy(true);
    try {
      const next = await liquidateSpace(active.id);
      replaceSpace(next);
      toast.push(`Liquidated all ${next.name} positions to cash`, "info");
    } finally {
      setBusy(false);
    }
  }

  async function handleTransfer(sign: 1 | -1) {
    if (!active) return;
    const raw = Number(transferAmt);
    if (!Number.isFinite(raw) || raw < 1) {
      toast.push("Enter at least $1.00", "error");
      return;
    }
    setBusy(true);
    try {
      const next = await transferSpaceCapital(active.id, sign * raw);
      replaceSpace(next);
      toast.push(
        `${sign > 0 ? "Deposited" : "Withdrew"} ${fmtCurrency(raw)} ${sign > 0 ? "into" : "from"} ${next.name} (paper)`,
        "success"
      );
    } catch (err: unknown) {
      toast.push(err instanceof Error ? err.message : "Transfer failed", "error");
    } finally {
      setBusy(false);
    }
  }

  async function handleReset() {
    if (!active) return;
    setBusy(true);
    try {
      const next = await resetSpace(active.id);
      replaceSpace(next);
      setAutoStep(false);
      toast.push(`Reset ${next.name} to ${fmtCurrency(next.starting_capital)}`, "success");
    } finally {
      setBusy(false);
    }
  }

  async function handleDelete() {
    if (!active) return;
    setBusy(true);
    try {
      await deleteSpace(active.id);
      setAutoStep(false);
      setSpaces((prev) => {
        const rest = prev.filter((s) => s.id !== active.id);
        setSelectedId(rest[0]?.id ?? null);
        return rest;
      });
      toast.push(`Deleted space “${active.name}”`, "info");
    } finally {
      setBusy(false);
    }
  }

  const totalEq = spaces.reduce((a, s) => a + s.equity, 0);
  const runningCount = spaces.filter((s) => s.status === "running").length;
  const pausedAlertCount = spaces.filter(
    (s) => s.status === "cooldown" || s.status === "depleted"
  ).length;
  const alertTotal = spaces.reduce(
    (a, s) => a + s.alerts.filter((al) => al.severity !== "info").length,
    0
  );

  const openPositions = active ? Object.values(active.positions) : [];
  const invested = openPositions.reduce((a, p) => a + p.market_value, 0);
  const activeDrawdown =
    active && active.peak_equity > 0 ? 1 - active.equity / active.peak_equity : 0;

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-[16px] font-semibold tracking-tight text-[#F0F3FA]">
              Quant Spaces
            </h1>
            <span className="rounded border border-[#2A2E39] bg-[#161A25] px-1.5 py-0.5 font-mono text-[10px] text-[#B2B5BE]">
              PAPER ONLY · DEMO BARS
            </span>
          </div>
          <p className="mt-0.5 text-[12px] text-[#787B86]">
            Isolated virtual capital sleeves that deploy, liquidate back to cash, and re-enter on deterministic signals — auto-pausing with a post-mortem after consistent losses or drawdown.
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            setFormErr(null);
            setModalOpen(true);
          }}
          className="hx-btn inline-flex h-8 items-center gap-1.5 rounded bg-[#2962FF] px-3 text-[12px] font-medium text-white hover:bg-[#1E53E5]"
        >
          <Plus className="h-3.5 w-3.5" aria-hidden="true" />
          <span>New Space</span>
        </button>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-2 gap-px overflow-hidden rounded border border-[#2A2E39] bg-[#2A2E39] lg:grid-cols-4">
        <div className="bg-[#161A25] px-4 py-3">
          <div className="text-[10px] uppercase tracking-wider text-[#787B86]">
            Combined Paper Equity
          </div>
          <div className="mt-1 font-mono text-[18px] font-semibold tabular-nums text-[#F0F3FA]">
            {fmtCurrency(totalEq)}
          </div>
        </div>
        <div className="bg-[#161A25] px-4 py-3">
          <div className="text-[10px] uppercase tracking-wider text-[#787B86]">
            Active Sleeves
          </div>
          <div className="mt-1 font-mono text-[18px] font-semibold tabular-nums text-[#F0F3FA]">
            {runningCount} / {spaces.length}
          </div>
        </div>
        <div className="bg-[#161A25] px-4 py-3">
          <div className="text-[10px] uppercase tracking-wider text-[#787B86]">
            Cooldown / Depleted
          </div>
          <div
            className={cn(
              "mt-1 font-mono text-[18px] font-semibold tabular-nums",
              pausedAlertCount > 0 ? "text-[#FBBF24]" : "text-[#F0F3FA]"
            )}
          >
            {pausedAlertCount}
          </div>
        </div>
        <div className="bg-[#161A25] px-4 py-3">
          <div className="text-[10px] uppercase tracking-wider text-[#787B86]">
            Risk Alerts Logged
          </div>
          <div
            className={cn(
              "mt-1 font-mono text-[18px] font-semibold tabular-nums",
              alertTotal > 0 ? "text-[#F23645]" : "text-[#F0F3FA]"
            )}
          >
            {alertTotal}
          </div>
        </div>
      </div>

      {spaces.length === 0 ? (
        <section className="flex flex-col items-center justify-center rounded border border-dashed border-[#363A45] bg-[#161A25] px-6 py-12 text-center">
          <h2 className="text-[14px] font-semibold text-[#F0F3FA]">
            Create your first Quant Space
          </h2>
          <p className="mt-1.5 max-w-lg text-[12px] leading-relaxed text-[#787B86]">
            Allocate virtual paper capital into as many independent sleeves as you want. Each sleeve runs deterministic strategies (never an LLM placing orders directly), automatically liquidates and cools down on loss streaks or drawdown breaches, and writes a structured post-mortem analyzing what went wrong.
          </p>
          <div className="mt-5 flex flex-wrap justify-center gap-2">
            {TEMPLATES.map((tpl) => (
              <button
                key={tpl.label}
                type="button"
                onClick={() => {
                  setName(tpl.name);
                  setSymbols(tpl.symbols);
                  setStrategyId(tpl.strategy_id);
                  setCapital(tpl.starting_capital);
                  setRiskProfile(tpl.risk_profile);
                  setMaxLossStreak(tpl.max_loss_streak);
                  setMaxDdPct(tpl.max_drawdown_pct);
                  setModalOpen(true);
                }}
                className="hx-btn rounded border border-[#363A45] bg-[#131722] px-3 py-2 text-[12px] font-medium text-[#D1D4DC] hover:border-[#2962FF] hover:text-[#F0F3FA]"
              >
                {tpl.label}
              </button>
            ))}
          </div>
        </section>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[310px_1fr]">
          {/* Spaces List */}
          <aside className="overflow-hidden rounded border border-[#2A2E39] bg-[#161A25]">
            <div className="border-b border-[#2A2E39] px-3 py-2 text-[11px] font-semibold uppercase tracking-wider text-[#B2B5BE]">
              Sleeves ({spaces.length})
            </div>
            <div className="divide-y divide-[#2A2E39]/60">
              {spaces.map((sp) => {
                const isSelected = active?.id === sp.id;
                const pnl = sp.equity - sp.starting_capital;
                const spark = sp.equity_curve.slice(-24).map((p) => p.equity);
                return (
                  <button
                    key={sp.id}
                    type="button"
                    onClick={() => {
                      setSelectedId(sp.id);
                      setAutoStep(false);
                    }}
                    className={cn(
                      "hx-row block w-full px-3 py-3 text-left",
                      isSelected ? "bg-[#1E222D]" : "hover:bg-[#1E222D]/60"
                    )}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5">
                          {isSelected && (
                            <span className="h-3 w-[2px] rounded bg-[#2962FF]" aria-hidden="true" />
                          )}
                          <span className="truncate text-[12px] font-semibold text-[#F0F3FA]">
                            {sp.name}
                          </span>
                        </div>
                        <div className="mt-0.5 truncate font-mono text-[10px] text-[#787B86]">
                          {sp.symbols.join(", ")} · {sp.strategy_id}
                        </div>
                      </div>
                      <span
                        className={cn(
                          "shrink-0 rounded border px-1.5 py-px font-mono text-[9px] font-semibold uppercase",
                          statusBadgeCls(sp.status)
                        )}
                      >
                        {sp.status}
                      </span>
                    </div>

                    <div className="mt-2.5 flex items-end justify-between gap-2">
                      <div className="font-mono tabular-nums">
                        <div className="text-[13px] font-semibold text-[#F0F3FA]">
                          {fmtCurrency(sp.equity)}
                        </div>
                        <div
                          className={cn(
                            "text-[10px]",
                            pnl > 0
                              ? "text-[#089981]"
                              : pnl < 0
                                ? "text-[#F23645]"
                                : "text-[#787B86]"
                          )}
                        >
                          {fmtSignedCurrency(pnl)} · streak {sp.consecutive_losses}/{sp.max_loss_streak}
                        </div>
                      </div>
                      <Sparkline values={spark} positive={pnl >= 0} width={56} height={20} />
                    </div>
                  </button>
                );
              })}
            </div>
          </aside>

          {/* Selected Space Console */}
          {active && (
            <div className="min-w-0 space-y-4">
              {/* Action Toolbar */}
              <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-[#2A2E39] bg-[#161A25] p-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="truncate text-[14px] font-semibold text-[#F0F3FA]">
                      {active.name}
                    </h2>
                    <span
                      className={cn(
                        "rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase",
                        statusBadgeCls(active.status)
                      )}
                    >
                      {active.status}
                    </span>
                    <span className="font-mono text-[10px] text-[#787B86]">
                      {active.risk_profile} · {active.cycles_run} cycles
                    </span>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-1.5">
                  <button
                    type="button"
                    disabled={busy || active.status !== "running"}
                    onClick={() => void handleStep(10)}
                    className="hx-btn inline-flex h-7 items-center gap-1 rounded bg-[#2962FF] px-2.5 font-mono text-[11px] font-medium text-white hover:bg-[#1E53E5] disabled:opacity-40"
                  >
                    <Play className="h-3 w-3 fill-current" aria-hidden="true" />
                    <span>Step 10</span>
                  </button>
                  <button
                    type="button"
                    disabled={busy || active.status !== "running"}
                    onClick={() => void handleStep(30)}
                    className="hx-btn h-7 rounded border border-[#363A45] bg-[#131722] px-2.5 font-mono text-[11px] text-[#D1D4DC] hover:bg-[#1E222D] disabled:opacity-40"
                  >
                    Step 30
                  </button>
                  <button
                    type="button"
                    disabled={active.status !== "running"}
                    onClick={() => setAutoStep((p) => !p)}
                    className={cn(
                      "hx-btn h-7 rounded border px-2.5 font-mono text-[11px] disabled:opacity-40",
                      autoStep
                        ? "border-[#089981] bg-[#089981]/15 text-[#089981]"
                        : "border-[#363A45] bg-[#131722] text-[#D1D4DC] hover:bg-[#1E222D]"
                    )}
                  >
                    {autoStep ? "Stop Auto" : "Auto-Run"}
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handleToggle()}
                    className="hx-btn inline-flex h-7 items-center gap-1 rounded border border-[#363A45] bg-[#131722] px-2.5 text-[11px] text-[#D1D4DC] hover:bg-[#1E222D] disabled:opacity-40"
                  >
                    {active.status === "running" ? (
                      <>
                        <Pause className="h-3 w-3" aria-hidden="true" />
                        <span>Pause</span>
                      </>
                    ) : (
                      <>
                        <Play className="h-3 w-3" aria-hidden="true" />
                        <span>Resume</span>
                      </>
                    )}
                  </button>
                  <button
                    type="button"
                    disabled={busy || openPositions.length === 0}
                    onClick={() => void handleLiquidate()}
                    className="hx-btn inline-flex h-7 items-center gap-1 rounded border border-[#363A45] bg-[#131722] px-2.5 text-[11px] text-[#D1D4DC] hover:border-[#D97706] hover:text-[#FBBF24] disabled:opacity-40"
                  >
                    <Banknote className="h-3 w-3" aria-hidden="true" />
                    <span>Liquidate</span>
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handleReset()}
                    aria-label="Reset space"
                    title="Reset to starting capital"
                    className="hx-btn flex h-7 w-7 items-center justify-center rounded border border-[#363A45] bg-[#131722] text-[#787B86] hover:bg-[#1E222D] hover:text-[#F0F3FA]"
                  >
                    <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handleDelete()}
                    aria-label="Delete space"
                    title="Delete space"
                    className="hx-btn flex h-7 w-7 items-center justify-center rounded border border-[#363A45] bg-[#131722] text-[#787B86] hover:border-[#F23645] hover:text-[#F23645]"
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                </div>
              </div>

              {/* Cooldown / Depleted Alert Banner */}
              {(active.status === "cooldown" || active.status === "depleted") && (
                <div className="flex items-start gap-2.5 rounded border border-[#D97706]/50 bg-[#D97706]/10 px-4 py-3 text-[12px] text-[#FBBF24]">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                  <div className="min-w-0 flex-1">
                    <div className="font-semibold">
                      {active.status === "depleted"
                        ? `Capital floor reached (${active.cooldown_reason})`
                        : `Taking a break — auto-paused (${active.cooldown_reason})`}
                    </div>
                    <div className="mt-0.5 text-[11px] text-[#D1D4DC]">
                      Open positions were liquidated back to cash. Inspect the{" "}
                      <button
                        type="button"
                        onClick={() => setDetailTab("postmortems")}
                        className="underline hover:text-white"
                      >
                        Post-Mortem analysis
                      </button>{" "}
                      before resuming or resetting.
                    </div>
                  </div>
                </div>
              )}

              {/* Metrics Strip */}
              <div className="grid grid-cols-2 gap-px overflow-hidden rounded border border-[#2A2E39] bg-[#2A2E39] sm:grid-cols-6">
                {[
                  { label: "Cash", value: fmtCurrency(active.cash), cls: "text-[#F0F3FA]" },
                  { label: "Invested", value: fmtCurrency(invested), cls: "text-[#D1D4DC]" },
                  {
                    label: "Realized PnL",
                    value: fmtSignedCurrency(active.realized_pnl),
                    cls:
                      active.realized_pnl > 0
                        ? "text-[#089981]"
                        : active.realized_pnl < 0
                          ? "text-[#F23645]"
                          : "text-[#F0F3FA]",
                  },
                  { label: "Fees Paid", value: fmtCurrency(active.total_fees), cls: "text-[#B2B5BE]" },
                  {
                    label: "Drawdown",
                    value: `${(activeDrawdown * 100).toFixed(2)}%`,
                    cls:
                      activeDrawdown >= active.max_drawdown_pct * 0.75
                        ? "text-[#F23645]"
                        : "text-[#D1D4DC]",
                  },
                  {
                    label: "Loss Streak",
                    value: `${active.consecutive_losses} / ${active.max_loss_streak}`,
                    cls:
                      active.consecutive_losses >= active.max_loss_streak
                        ? "text-[#F23645]"
                        : "text-[#D1D4DC]",
                  },
                ].map((m) => (
                  <div key={m.label} className="bg-[#161A25] px-3 py-2">
                    <div className="text-[10px] uppercase tracking-wider text-[#787B86]">
                      {m.label}
                    </div>
                    <div
                      className={cn(
                        "mt-0.5 font-mono text-[13px] font-semibold tabular-nums",
                        m.cls
                      )}
                    >
                      {m.value}
                    </div>
                  </div>
                ))}
              </div>

              {/* Paper Capital Deposit / Withdraw Bar */}
              <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-[#2A2E39] bg-[#161A25] px-3 py-2 text-[11px]">
                <span className="text-[#787B86]">
                  Virtual paper balance transfer (real-money deposits go directly to your broker — see Settings → Funding &amp; App)
                </span>
                <div className="flex items-center gap-1.5">
                  <input
                    type="number"
                    min="1"
                    step="50"
                    aria-label="Paper transfer amount"
                    value={transferAmt}
                    onChange={(e) => setTransferAmt(e.target.value)}
                    className="h-7 w-24 rounded border border-[#363A45] bg-[#131722] px-2 font-mono text-[11px] tabular-nums text-[#F0F3FA]"
                  />
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handleTransfer(1)}
                    className="hx-btn h-7 rounded border border-[#089981]/50 bg-[#089981]/10 px-2.5 font-mono text-[10px] font-semibold text-[#089981] hover:bg-[#089981]/20 disabled:opacity-40"
                  >
                    + Deposit
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handleTransfer(-1)}
                    className="hx-btn h-7 rounded border border-[#363A45] bg-[#131722] px-2.5 font-mono text-[10px] font-semibold text-[#D1D4DC] hover:bg-[#1E222D] disabled:opacity-40"
                  >
                    − Withdraw
                  </button>
                </div>
              </div>

              {/* Equity Curve */}
              <section className="overflow-hidden rounded border border-[#2A2E39] bg-[#131722]">
                <EquityCurveChart
                  equity={active.equity_curve}
                  height={240}
                  label={`${active.name} Equity`}
                />
              </section>

              {/* Detail Tabs */}
              <section className="overflow-hidden rounded border border-[#2A2E39] bg-[#161A25]">
                <div className="flex items-center gap-1 border-b border-[#2A2E39] px-3 py-1.5">
                  {(
                    [
                      ["positions", `Positions (${openPositions.length})`],
                      ["trades", `Trades (${active.trades.length})`],
                      ["postmortems", `Post-Mortems (${active.post_mortems.length})`],
                      ["alerts", `Alerts (${active.alerts.length})`],
                    ] as Array<[DetailTab, string]>
                  ).map(([id, label]) => (
                    <button
                      key={id}
                      type="button"
                      onClick={() => setDetailTab(id)}
                      className={cn(
                        "hx-btn rounded px-2.5 py-1 text-[11px] font-medium whitespace-nowrap",
                        detailTab === id
                          ? "bg-[#1E222D] text-[#F0F3FA]"
                          : "text-[#787B86] hover:text-[#D1D4DC]"
                      )}
                    >
                      {label}
                    </button>
                  ))}
                </div>

                {detailTab === "positions" && (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left font-mono text-[11px] tabular-nums">
                      <thead className="border-b border-[#2A2E39] bg-[#131722] text-[10px] uppercase tracking-wider text-[#787B86]">
                        <tr>
                          <th className="px-4 py-2 font-medium">Symbol</th>
                          <th className="px-4 py-2 text-right font-medium">Qty</th>
                          <th className="px-4 py-2 text-right font-medium">Avg Entry</th>
                          <th className="px-4 py-2 text-right font-medium">Last</th>
                          <th className="px-4 py-2 text-right font-medium">Value</th>
                          <th className="px-4 py-2 text-right font-medium">Unreal. PnL</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#2A2E39]/60">
                        {openPositions.length === 0 ? (
                          <tr>
                            <td colSpan={6} className="px-4 py-6 text-center font-sans text-[#787B86]">
                              100% in cash — click Step 10 or Auto-Run to evaluate signals.
                            </td>
                          </tr>
                        ) : (
                          openPositions.map((p) => (
                            <tr key={p.symbol} className="hx-row hover:bg-[#1E222D]">
                              <td className="px-4 py-2 font-semibold text-[#F0F3FA]">{p.symbol}</td>
                              <td className="px-4 py-2 text-right text-[#D1D4DC]">{p.qty.toFixed(4)}</td>
                              <td className="px-4 py-2 text-right text-[#B2B5BE]">{fmtPrice(p.avg_price)}</td>
                              <td className="px-4 py-2 text-right text-[#D1D4DC]">{fmtPrice(p.last_price)}</td>
                              <td className="px-4 py-2 text-right text-[#D1D4DC]">{fmtCurrency(p.market_value)}</td>
                              <td
                                className={cn(
                                  "px-4 py-2 text-right",
                                  p.unrealized_pnl >= 0 ? "text-[#089981]" : "text-[#F23645]"
                                )}
                              >
                                {fmtSignedCurrency(p.unrealized_pnl)}
                              </td>
                            </tr>
                          ))
                        )}
                      </tbody>
                    </table>
                  </div>
                )}

                {detailTab === "trades" && (
                  <div className="max-h-64 overflow-auto">
                    <table className="w-full text-left font-mono text-[11px] tabular-nums">
                      <thead className="sticky top-0 border-b border-[#2A2E39] bg-[#131722] text-[10px] uppercase tracking-wider text-[#787B86]">
                        <tr>
                          <th className="px-4 py-2 font-medium">Symbol</th>
                          <th className="px-4 py-2 font-medium">Side</th>
                          <th className="px-4 py-2 font-medium">Reason</th>
                          <th className="px-4 py-2 text-right font-medium">Price</th>
                          <th className="px-4 py-2 text-right font-medium">Fee</th>
                          <th className="px-4 py-2 text-right font-medium">Realized PnL</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#2A2E39]/60">
                        {active.trades.length === 0 ? (
                          <tr>
                            <td colSpan={6} className="px-4 py-6 text-center font-sans text-[#787B86]">
                              No trades executed yet.
                            </td>
                          </tr>
                        ) : (
                          active.trades.map((t) => (
                            <tr key={t.trade_id} className="hx-row hover:bg-[#1E222D]">
                              <td className="px-4 py-1.5 font-semibold text-[#F0F3FA]">{t.symbol}</td>
                              <td className={cn("px-4 py-1.5 uppercase", t.side === "buy" ? "text-[#089981]" : "text-[#F23645]")}>
                                {t.side}
                              </td>
                              <td className="px-4 py-1.5 text-[#787B86]">{t.reason}</td>
                              <td className="px-4 py-1.5 text-right text-[#D1D4DC]">{fmtPrice(t.price)}</td>
                              <td className="px-4 py-1.5 text-right text-[#787B86]">{fmtCurrency(t.fee)}</td>
                              <td
                                className={cn(
                                  "px-4 py-1.5 text-right",
                                  t.side === "buy"
                                    ? "text-[#787B86]"
                                    : t.realized_pnl >= 0
                                      ? "text-[#089981]"
                                      : "text-[#F23645]"
                                )}
                              >
                                {t.side === "buy" ? "—" : fmtSignedCurrency(t.realized_pnl)}
                              </td>
                            </tr>
                          ))
                        )}
                      </tbody>
                    </table>
                  </div>
                )}

                {detailTab === "postmortems" && (
                  <div className="divide-y divide-[#2A2E39]/60 p-4">
                    {active.post_mortems.length === 0 ? (
                      <p className="py-4 text-center text-[12px] text-[#787B86]">
                        No post-mortems yet. When this space hits its loss-streak, drawdown, or capital floor limit, it automatically flattens, pauses, notifies you, and writes a diagnostic here.
                      </p>
                    ) : (
                      active.post_mortems.map((pm) => (
                        <article key={pm.id} className="space-y-2 py-3 first:pt-0 last:pb-0">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-mono text-[11px] font-semibold text-[#FBBF24]">
                              Trigger: {pm.trigger}
                            </span>
                            <span className="font-mono text-[10px] text-[#787B86]">
                              {fmtTimestamp(pm.timestamp)} · {pm.analyst_mode}
                            </span>
                          </div>
                          <p className="text-[12px] leading-relaxed text-[#D1D4DC]">{pm.summary}</p>
                          <div className="grid gap-3 pt-1 sm:grid-cols-2">
                            <div className="rounded border border-[#2A2E39] bg-[#131722] p-2.5">
                              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#787B86]">
                                What Went Wrong
                              </div>
                              <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[11px] text-[#D1D4DC]">
                                {pm.lessons.map((l) => (
                                  <li key={l}>{l}</li>
                                ))}
                              </ul>
                            </div>
                            <div className="rounded border border-[#2A2E39] bg-[#131722] p-2.5">
                              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#787B86]">
                                Next Hypotheses to Test
                              </div>
                              <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[11px] text-[#D1D4DC]">
                                {pm.next_hypotheses.map((h) => (
                                  <li key={h}>{h}</li>
                                ))}
                              </ul>
                            </div>
                          </div>
                        </article>
                      ))
                    )}
                  </div>
                )}

                {detailTab === "alerts" && (
                  <div className="max-h-64 divide-y divide-[#2A2E39]/60 overflow-y-auto">
                    {active.alerts.length === 0 ? (
                      <p className="p-6 text-center text-[12px] text-[#787B86]">No alerts.</p>
                    ) : (
                      active.alerts.map((al) => (
                        <div key={al.alert_id} className="flex items-start justify-between gap-3 px-4 py-2.5">
                          <div className="min-w-0">
                            <div
                              className={cn(
                                "text-[12px] font-medium",
                                al.severity === "critical"
                                  ? "text-[#F23645]"
                                  : al.severity === "warn"
                                    ? "text-[#FBBF24]"
                                    : "text-[#F0F3FA]"
                              )}
                            >
                              {al.title}
                            </div>
                            <div className="mt-0.5 text-[11px] text-[#787B86]">{al.message}</div>
                          </div>
                          <span className="shrink-0 font-mono text-[10px] text-[#787B86]">
                            {fmtTimestamp(al.timestamp)}
                          </span>
                        </div>
                      ))
                    )}
                  </div>
                )}
              </section>
            </div>
          )}
        </div>
      )}

      {/* Create Space Modal */}
      {modalOpen && (
        <div
          className="hx-fade-in fixed inset-0 z-50 flex items-center justify-center bg-black/65 p-4 overscroll-contain"
          role="dialog"
          aria-modal="true"
          aria-label="Create Quant Space"
          onClick={(e) => {
            if (e.target === e.currentTarget) setModalOpen(false);
          }}
        >
          <form
            onSubmit={handleCreate}
            className="hx-dialog-in w-full max-w-lg overflow-hidden rounded-md border border-[#363A45] bg-[#1E222D]"
          >
            <div className="flex items-center justify-between border-b border-[#2A2E39] px-4 py-3">
              <h2 className="text-[13px] font-semibold text-[#F0F3FA]">
                New Paper Quant Space
              </h2>
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                aria-label="Close dialog"
                className="hx-btn rounded p-1 text-[#787B86] hover:bg-[#2A2E39] hover:text-[#F0F3FA]"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>

            <div className="space-y-3 p-4 text-[12px]">
              <div className="flex flex-wrap gap-1.5">
                {TEMPLATES.map((tpl) => (
                  <button
                    key={tpl.label}
                    type="button"
                    onClick={() => {
                      setName(tpl.name);
                      setSymbols(tpl.symbols);
                      setStrategyId(tpl.strategy_id);
                      setCapital(tpl.starting_capital);
                      setRiskProfile(tpl.risk_profile);
                      setMaxLossStreak(tpl.max_loss_streak);
                      setMaxDdPct(tpl.max_drawdown_pct);
                    }}
                    className="hx-btn rounded border border-[#363A45] bg-[#131722] px-2 py-1 text-[10px] text-[#B2B5BE] hover:text-[#F0F3FA]"
                  >
                    {tpl.label}
                  </button>
                ))}
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block text-[11px] text-[#787B86] sm:col-span-2">
                  Space Name
                  <input
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="e.g. Momentum Sleeve #1"
                    className="hx-input mt-1 h-8 w-full rounded border border-[#363A45] bg-[#131722] px-2.5 text-[12px] text-[#F0F3FA]"
                  />
                </label>

                <label className="block text-[11px] text-[#787B86] sm:col-span-2">
                  Symbols (comma-separated)
                  <input
                    value={symbols}
                    onChange={(e) => setSymbols(e.target.value)}
                    placeholder="SPY, QQQ, BTC/USD"
                    className="hx-input mt-1 h-8 w-full rounded border border-[#363A45] bg-[#131722] px-2.5 font-mono text-[12px] text-[#F0F3FA]"
                  />
                </label>

                <label className="block text-[11px] text-[#787B86]">
                  Starting Paper Capital ($)
                  <input
                    type="number"
                    min="50"
                    max="1000000"
                    step="50"
                    value={capital}
                    onChange={(e) => setCapital(e.target.value)}
                    className="hx-input mt-1 h-8 w-full rounded border border-[#363A45] bg-[#131722] px-2.5 font-mono text-[12px] tabular-nums text-[#F0F3FA]"
                  />
                </label>

                <label className="block text-[11px] text-[#787B86]">
                  Strategy Engine
                  <select
                    value={strategyId}
                    onChange={(e) => setStrategyId(e.target.value)}
                    className="mt-1 h-8 w-full rounded border border-[#363A45] bg-[#131722] px-2 font-mono text-[12px] text-[#F0F3FA]"
                  >
                    <option value="ts_momentum">ts_momentum</option>
                    <option value="mean_reversion_rsi2">mean_reversion_rsi2</option>
                    <option value="vol_overlay">vol_overlay</option>
                    <option value="crypto_momentum_carry">crypto_momentum_carry</option>
                  </select>
                </label>

                <label className="block text-[11px] text-[#787B86]">
                  Risk Profile (unlevered ≤ 1x)
                  <select
                    value={riskProfile}
                    onChange={(e) => setRiskProfile(e.target.value as RiskProfile)}
                    className="mt-1 h-8 w-full rounded border border-[#363A45] bg-[#131722] px-2 font-mono text-[12px] text-[#F0F3FA]"
                  >
                    <option value="conservative">conservative (25% alloc)</option>
                    <option value="balanced">balanced (45% alloc)</option>
                    <option value="aggressive">aggressive (75% alloc)</option>
                  </select>
                </label>

                <label className="block text-[11px] text-[#787B86]">
                  Pause After Loss Streak
                  <input
                    type="number"
                    min="1"
                    max="20"
                    value={maxLossStreak}
                    onChange={(e) => setMaxLossStreak(e.target.value)}
                    className="hx-input mt-1 h-8 w-full rounded border border-[#363A45] bg-[#131722] px-2.5 font-mono text-[12px] tabular-nums text-[#F0F3FA]"
                  />
                </label>

                <label className="block text-[11px] text-[#787B86]">
                  Max Drawdown Pause (%)
                  <input
                    type="number"
                    min="2"
                    max="50"
                    value={maxDdPct}
                    onChange={(e) => setMaxDdPct(e.target.value)}
                    className="hx-input mt-1 h-8 w-full rounded border border-[#363A45] bg-[#131722] px-2.5 font-mono text-[12px] tabular-nums text-[#F0F3FA]"
                  />
                </label>

                <label className="block text-[11px] text-[#787B86]">
                  Capital Floor Stop (%)
                  <input
                    type="number"
                    min="0"
                    max="95"
                    value={floorPct}
                    onChange={(e) => setFloorPct(e.target.value)}
                    className="hx-input mt-1 h-8 w-full rounded border border-[#363A45] bg-[#131722] px-2.5 font-mono text-[12px] tabular-nums text-[#F0F3FA]"
                  />
                </label>
              </div>

              {formErr && (
                <p role="alert" className="font-mono text-[11px] text-[#F23645]">
                  {formErr}
                </p>
              )}

              <p className="rounded border border-[#2A2E39] bg-[#131722] px-3 py-2 text-[10px] leading-relaxed text-[#787B86]">
                Safety invariant: Spaces always run in <strong className="text-[#D1D4DC]">paper</strong> mode with deterministic signals and hard cash limits. LLMs never place orders.
              </p>
            </div>

            <div className="flex justify-end gap-2 border-t border-[#2A2E39] px-4 py-3">
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="hx-btn h-8 rounded border border-[#363A45] px-3 text-[12px] text-[#D1D4DC] hover:bg-[#2A2E39]"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={busy}
                className="hx-btn h-8 rounded bg-[#2962FF] px-3 text-[12px] font-medium text-white hover:bg-[#1E53E5] disabled:opacity-50"
              >
                {busy ? "Creating…" : "Create Space"}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
