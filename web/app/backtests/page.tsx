"use client";

import { useEffect, useMemo, useState } from "react";
import { Play } from "lucide-react";
import { EquityCurveChart } from "@/components/EquityCurveChart";
import {
  fetchBacktests,
  launchBacktest,
  type BacktestRun,
  type MonthlyReturn,
} from "@/lib/api";
import { cn, fmtCurrency, fmtPct, fmtPrice, fmtShortDate, fmtTimestamp } from "@/lib/format";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function MonthlyHeatmap({ returns }: { returns: MonthlyReturn[] }) {
  const byYear = useMemo(() => {
    const map = new Map<number, Map<number, number>>();
    for (const r of returns) {
      if (!map.has(r.year)) map.set(r.year, new Map());
      map.get(r.year)?.set(r.month, r.return_pct);
    }
    return [...map.entries()].sort((a, b) => a[0] - b[0]);
  }, [returns]);

  if (byYear.length === 0) {
    return <p className="p-4 text-[12px] text-[#787B86]">Insufficient span for monthly grid.</p>;
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left font-mono text-[11px] tabular-nums">
        <thead className="border-b border-[#2A2E39] bg-[#131722] text-[10px] uppercase tracking-wider text-[#787B86]">
          <tr>
            <th className="px-3 py-2 font-medium">Year</th>
            {MONTHS.map((m) => (
              <th key={m} className="px-2 py-2 text-right font-medium">
                {m}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-[#2A2E39]/60">
          {byYear.map(([year, months]) => (
            <tr key={year}>
              <td className="px-3 py-2 font-semibold text-[#D1D4DC]">{year}</td>
              {Array.from({ length: 12 }, (_, idx) => {
                const val = months.get(idx + 1);
                if (val === undefined) {
                  return (
                    <td key={idx} className="px-2 py-2 text-right text-[#363A45]">
                      —
                    </td>
                  );
                }
                const intensity = Math.min(0.45, Math.max(0.08, Math.abs(val) / 14));
                const bg =
                  val > 0
                    ? `rgba(8, 153, 129, ${intensity.toFixed(2)})`
                    : val < 0
                      ? `rgba(242, 54, 69, ${intensity.toFixed(2)})`
                      : "transparent";
                return (
                  <td
                    key={idx}
                    className={cn(
                      "px-2 py-2 text-right",
                      val > 0 ? "text-[#E6F7F4]" : val < 0 ? "text-[#FDECEE]" : "text-[#787B86]"
                    )}
                    style={{ backgroundColor: bg }}
                  >
                    {val > 0 ? `+${val.toFixed(1)}` : val.toFixed(1)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function BacktestsPage() {
  const [runs, setRuns] = useState<BacktestRun[]>([]);
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [strategyId, setStrategyId] = useState("ts_momentum");
  const [symbol, setSymbol] = useState("SPY");
  const [barsCount, setBarsCount] = useState(500);
  const [reportTab, setReportTab] = useState<"monthly" | "trades">("monthly");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchBacktests()
      .then((res) => setRuns(res.runs))
      .catch(() => {});
  }, []);

  async function handleRun(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const run = await launchBacktest(strategyId, symbol.trim() || "SPY", barsCount);
      setRuns((prev) => [run, ...prev]);
      setSelectedIndex(0);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to run backtest");
    } finally {
      setBusy(false);
    }
  }

  const active = runs[selectedIndex] ?? null;

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[16px] font-semibold tracking-tight text-[#F0F3FA]">
            Backtests
          </h1>
          <p className="mt-0.5 text-[12px] text-[#787B86]">
            Event-driven Phase 2 simulation: next-bar open fills, realistic costs, Deflated Sharpe scorecard.
          </p>
        </div>

        <form
          onSubmit={handleRun}
          className="flex flex-wrap items-center gap-2 rounded border border-[#2A2E39] bg-[#161A25] p-1.5"
        >
          <select
            value={strategyId}
            onChange={(e) => setStrategyId(e.target.value)}
            aria-label="Strategy"
            className="h-7 rounded border border-[#2A2E39] bg-[#131722] px-2 font-mono text-[11px] text-[#F0F3FA] focus:border-[#2962FF] focus:outline-none"
          >
            <option value="ts_momentum">ts_momentum</option>
            <option value="xs_momentum_12_1">xs_momentum_12_1</option>
            <option value="mean_reversion_rsi2">mean_reversion_rsi2</option>
            <option value="vol_overlay">vol_overlay</option>
            <option value="crypto_momentum_carry">crypto_momentum_carry</option>
          </select>
          <input
            value={symbol}
            onChange={(e) => setSymbol(e.target.value.toUpperCase())}
            aria-label="Symbol"
            placeholder="SPY"
            className="h-7 w-24 rounded border border-[#2A2E39] bg-[#131722] px-2 font-mono text-[11px] text-[#F0F3FA] placeholder-[#787B86] focus:border-[#2962FF] focus:outline-none"
          />
          <select
            value={barsCount}
            onChange={(e) => setBarsCount(Number(e.target.value))}
            aria-label="History length"
            className="h-7 rounded border border-[#2A2E39] bg-[#131722] px-2 font-mono text-[11px] text-[#B2B5BE] focus:border-[#2962FF] focus:outline-none"
          >
            <option value={360}>360 bars</option>
            <option value={500}>500 bars</option>
            <option value={1000}>1,000 bars</option>
          </select>
          <button
            type="submit"
            disabled={busy}
            className="hx-btn inline-flex h-7 items-center gap-1.5 rounded bg-[#2962FF] px-3 text-[11px] font-medium text-white hover:bg-[#1E53E5] disabled:opacity-50"
          >
            <Play className="h-3 w-3 fill-current" aria-hidden="true" />
            <span>{busy ? "Running…" : "Run Backtest"}</span>
          </button>
        </form>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded border border-[#F23645]/50 bg-[#F23645]/10 px-3 py-2 font-mono text-[11px] text-[#F23645]"
        >
          {error}
        </div>
      )}

      {active ? (
        <div className="space-y-4">
          {/* Scorecard Metrics Strip */}
          <div className="grid grid-cols-2 gap-px overflow-hidden rounded border border-[#2A2E39] bg-[#2A2E39] sm:grid-cols-4 lg:grid-cols-8">
            {[
              {
                label: "Total Return",
                value: fmtPct(active.metrics.total_return),
                cls: active.metrics.total_return >= 0 ? "text-[#089981]" : "text-[#F23645]",
              },
              {
                label: "CAGR",
                value: fmtPct(active.metrics.cagr),
                cls: active.metrics.cagr >= 0 ? "text-[#089981]" : "text-[#F23645]",
              },
              {
                label: "Sharpe",
                value: active.metrics.sharpe.toFixed(2),
                cls: active.metrics.sharpe >= 1 ? "text-[#089981]" : "text-[#F0F3FA]",
              },
              {
                label: "Sortino",
                value: active.metrics.sortino.toFixed(2),
                cls: "text-[#F0F3FA]",
              },
              {
                label: "DSR",
                value: active.dsr.toFixed(3),
                cls: active.dsr >= 0.95 ? "text-[#089981]" : "text-[#D97706]",
              },
              {
                label: "Max DD",
                value: fmtPct(active.metrics.max_drawdown),
                cls: "text-[#F23645]",
              },
              {
                label: "Hit Rate",
                value: fmtPct(active.metrics.hit_rate, 1),
                cls: "text-[#D1D4DC]",
              },
              {
                label: "Costs",
                value: fmtCurrency(active.metrics.total_costs),
                cls: "text-[#D1D4DC]",
              },
            ].map((stat) => (
              <div key={stat.label} className="bg-[#161A25] px-3 py-2.5">
                <div className="text-[10px] uppercase tracking-wider text-[#787B86]">
                  {stat.label}
                </div>
                <div
                  className={cn(
                    "mt-1 font-mono text-[14px] font-semibold tabular-nums",
                    stat.cls
                  )}
                >
                  {stat.value}
                </div>
              </div>
            ))}
          </div>

          {/* Interactive Equity vs Benchmark + Drawdown */}
          <section className="overflow-hidden rounded border border-[#2A2E39] bg-[#131722]">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#2A2E39] bg-[#161A25] px-4 py-2">
              <div className="flex items-center gap-2">
                <h2 className="text-[11px] font-semibold uppercase tracking-wider text-[#B2B5BE]">
                  {active.strategy_id} · {active.symbol}
                </h2>
                {active.demo_data && (
                  <span className="rounded border border-[#2A2E39] bg-[#131722] px-1.5 py-px font-mono text-[9px] text-[#B2B5BE]">
                    DEMO BARS
                  </span>
                )}
              </div>
              <span className="font-mono text-[10px] text-[#787B86]">
                Solid = Strategy · Dashed = Buy &amp; Hold · Lower = Underwater DD
              </span>
            </div>
            <EquityCurveChart
              equity={active.equity_curve}
              benchmark={active.benchmark_curve}
              drawdown={active.drawdown_curve}
              height={320}
              label={`${active.strategy_id} (${active.symbol})`}
            />
          </section>

          {/* Monthly Returns & Trades Tabs */}
          <section className="overflow-hidden rounded border border-[#2A2E39] bg-[#161A25]">
            <div className="flex items-center gap-1 border-b border-[#2A2E39] px-3 py-1.5">
              <button
                type="button"
                onClick={() => setReportTab("monthly")}
                className={cn(
                  "hx-btn rounded px-2.5 py-1 text-[11px] font-medium",
                  reportTab === "monthly"
                    ? "bg-[#1E222D] text-[#F0F3FA]"
                    : "text-[#787B86] hover:text-[#D1D4DC]"
                )}
              >
                Monthly Returns (%)
              </button>
              <button
                type="button"
                onClick={() => setReportTab("trades")}
                className={cn(
                  "hx-btn rounded px-2.5 py-1 text-[11px] font-medium",
                  reportTab === "trades"
                    ? "bg-[#1E222D] text-[#F0F3FA]"
                    : "text-[#787B86] hover:text-[#D1D4DC]"
                )}
              >
                Fills ({active.trades?.length ?? 0})
              </button>
            </div>

            {reportTab === "monthly" ? (
              <MonthlyHeatmap returns={active.monthly_returns ?? []} />
            ) : (
              <div className="max-h-64 overflow-auto">
                <table className="w-full text-left font-mono text-[11px] tabular-nums">
                  <thead className="sticky top-0 border-b border-[#2A2E39] bg-[#131722] text-[10px] uppercase tracking-wider text-[#787B86]">
                    <tr>
                      <th className="px-4 py-2 font-medium">Date</th>
                      <th className="px-4 py-2 font-medium">Symbol</th>
                      <th className="px-4 py-2 font-medium">Side</th>
                      <th className="px-4 py-2 text-right font-medium">Qty</th>
                      <th className="px-4 py-2 text-right font-medium">Fill Price</th>
                      <th className="px-4 py-2 text-right font-medium">Cost</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#2A2E39]/60">
                    {active.trades && active.trades.length > 0 ? (
                      active.trades.map((t) => (
                        <tr key={t.fill_id} className="hx-row hover:bg-[#1E222D]">
                          <td className="px-4 py-1.5 text-[#787B86]">
                            {fmtShortDate(t.timestamp)}
                          </td>
                          <td className="px-4 py-1.5 font-semibold text-[#F0F3FA]">{t.symbol}</td>
                          <td
                            className={cn(
                              "px-4 py-1.5 uppercase",
                              t.side === "buy" ? "text-[#089981]" : "text-[#F23645]"
                            )}
                          >
                            {t.side}
                          </td>
                          <td className="px-4 py-1.5 text-right text-[#D1D4DC]">{t.quantity}</td>
                          <td className="px-4 py-1.5 text-right text-[#D1D4DC]">
                            {fmtPrice(t.price)}
                          </td>
                          <td className="px-4 py-1.5 text-right text-[#787B86]">
                            {fmtCurrency(t.total_cost)}
                          </td>
                        </tr>
                      ))
                    ) : (
                      <tr>
                        <td colSpan={6} className="px-4 py-6 text-center font-sans text-[#787B86]">
                          No fills executed in this run.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      ) : (
        <div className="flex h-56 flex-col items-center justify-center rounded border border-dashed border-[#363A45] bg-[#161A25] text-center">
          <p className="text-[13px] font-medium text-[#D1D4DC]">No backtest runs yet</p>
          <p className="mt-1 max-w-md text-[12px] text-[#787B86]">
            Select a strategy and symbol above and click Run Backtest to execute a Phase 2
            event-driven simulation with equity vs benchmark, drawdown, monthly heatmap, and fills.
          </p>
        </div>
      )}

      {/* Run History Comparison Table */}
      <section className="overflow-hidden rounded border border-[#2A2E39] bg-[#161A25]">
        <div className="border-b border-[#2A2E39] px-4 py-2.5">
          <h2 className="text-[11px] font-semibold uppercase tracking-wider text-[#B2B5BE]">
            Run History ({runs.length})
          </h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[12px]">
            <thead className="border-b border-[#2A2E39] bg-[#131722] font-mono text-[10px] uppercase tracking-wider text-[#787B86]">
              <tr>
                <th className="px-4 py-2 font-medium">Strategy</th>
                <th className="px-4 py-2 font-medium">Symbol</th>
                <th className="px-4 py-2 font-medium">Run Time</th>
                <th className="px-4 py-2 text-right font-medium">Return</th>
                <th className="px-4 py-2 text-right font-medium">Sharpe</th>
                <th className="px-4 py-2 text-right font-medium">DSR</th>
                <th className="px-4 py-2 text-right font-medium">Max DD</th>
                <th className="px-4 py-2 text-right font-medium">Costs</th>
                <th className="px-4 py-2 text-right font-medium">Trades</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#2A2E39]/60 font-mono text-[11px] tabular-nums">
              {runs.length === 0 ? (
                <tr>
                  <td colSpan={9} className="px-4 py-5 text-center font-sans text-[#787B86]">
                    Executed runs appear here for side-by-side comparison.
                  </td>
                </tr>
              ) : (
                runs.map((r, i) => {
                  const selected = i === selectedIndex;
                  return (
                    <tr
                      key={`${r.created_at}-${i}`}
                      tabIndex={0}
                      onClick={() => setSelectedIndex(i)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          setSelectedIndex(i);
                        }
                      }}
                      className={cn(
                        "hx-row cursor-pointer",
                        selected ? "bg-[#1E222D]" : "hover:bg-[#1E222D]/60"
                      )}
                    >
                      <td className="px-4 py-2 font-semibold text-[#F0F3FA]">
                        <span className="inline-flex items-center gap-2">
                          {selected && (
                            <span className="h-3 w-[2px] rounded bg-[#2962FF]" aria-hidden="true" />
                          )}
                          {r.strategy_id}
                        </span>
                      </td>
                      <td className="px-4 py-2 text-[#B2B5BE]">{r.symbol}</td>
                      <td className="px-4 py-2 text-[#787B86]">{fmtTimestamp(r.created_at)}</td>
                      <td
                        className={cn(
                          "px-4 py-2 text-right",
                          r.metrics.total_return >= 0 ? "text-[#089981]" : "text-[#F23645]"
                        )}
                      >
                        {fmtPct(r.metrics.total_return)}
                      </td>
                      <td className="px-4 py-2 text-right text-[#F0F3FA]">
                        {r.metrics.sharpe.toFixed(2)}
                      </td>
                      <td
                        className={cn(
                          "px-4 py-2 text-right",
                          r.dsr >= 0.95 ? "text-[#089981]" : "text-[#D97706]"
                        )}
                      >
                        {r.dsr.toFixed(3)}
                      </td>
                      <td className="px-4 py-2 text-right text-[#F23645]">
                        {fmtPct(r.metrics.max_drawdown)}
                      </td>
                      <td className="px-4 py-2 text-right text-[#787B86]">
                        {fmtCurrency(r.metrics.total_costs)}
                      </td>
                      <td className="px-4 py-2 text-right text-[#D1D4DC]">
                        {r.metrics.total_trades}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
