"use client";

import { useEffect, useMemo, useState } from "react";
import { CheckCircle2, XCircle } from "lucide-react";
import {
  evaluatePromotion,
  fetchStrategies,
  toggleStrategy,
  type PromotionReport,
  type StrategyInfo,
} from "@/lib/api";
import { cn } from "@/lib/format";

const STAGES = ["all", "research", "validated", "paper", "live"] as const;

const CHECK_LABELS: Record<string, string> = {
  oos_sharpe_after_costs: "Walk-forward OOS Sharpe ≥ 1.0 after costs",
  deflated_sharpe: "Deflated Sharpe Ratio ≥ 0.95",
  pbo_limit: "Probability of Backtest Overfitting ≤ 0.30",
  holdout_once_passed: "Locked 20% holdout passed once (logged)",
  mc_p95_drawdown: "Monte Carlo 95th-percentile DD ≤ 20%",
  paper_trading_30d: "≥ 30 trading days of paper trading in range",
  user_sign_off: "Explicit user sign-off recorded",
};

export default function StrategiesPage() {
  const [strategies, setStrategies] = useState<StrategyInfo[]>([]);
  const [stageFilter, setStageFilter] = useState<(typeof STAGES)[number]>("all");
  const [error, setError] = useState<string | null>(null);

  // Interactive Promotion Gate Evaluator
  const [evalId, setEvalId] = useState("ts_momentum");
  const [oosSharpe, setOosSharpe] = useState("1.15");
  const [dsr, setDsr] = useState("0.96");
  const [pbo, setPbo] = useState("0.18");
  const [mcDd, setMcDd] = useState("0.14");
  const [paperDays, setPaperDays] = useState("0");
  const [holdoutPassed, setHoldoutPassed] = useState(false);
  const [paperInRange, setPaperInRange] = useState(true);
  const [signedOff, setSignedOff] = useState(false);
  const [evalBusy, setEvalBusy] = useState(false);
  const [report, setReport] = useState<PromotionReport | null>(null);

  useEffect(() => {
    fetchStrategies()
      .then((res) => setStrategies(res.strategies))
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : "Unable to load strategies")
      );
  }, []);

  async function onToggle(s: StrategyInfo) {
    try {
      const updated = await toggleStrategy(s.id, !s.enabled);
      setStrategies((prev) => prev.map((item) => (item.id === updated.id ? updated : item)));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Toggle failed");
    }
  }

  async function handleEvaluate(e: React.FormEvent) {
    e.preventDefault();
    setEvalBusy(true);
    setError(null);
    try {
      const res = await evaluatePromotion({
        strategy_id: evalId,
        version: "v1",
        oos_sharpe_after_costs: Number(oosSharpe),
        dsr: Number(dsr),
        pbo: Number(pbo),
        holdout_passed: holdoutPassed,
        holdout_logged: holdoutPassed,
        mc_p95_drawdown: Number(mcDd),
        paper_trading_days: Number(paperDays),
        paper_in_expected_range: paperInRange,
        user_signed_off: signedOff,
        live_days_in_range: 0,
      });
      setReport(res);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Promotion evaluation failed");
    } finally {
      setEvalBusy(false);
    }
  }

  const visible = useMemo(
    () =>
      stageFilter === "all"
        ? strategies
        : strategies.filter((s) => s.stage === stageFilter),
    [strategies, stageFilter]
  );

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[16px] font-semibold tracking-tight text-[#F0F3FA]">
            Strategies
          </h1>
          <p className="mt-0.5 text-[12px] text-[#787B86]">
            Pipeline: research → validated → paper (≥ 30 trading days) → live (starts at 10% size).
          </p>
        </div>

        <div className="flex items-center gap-0.5 rounded border border-[#2A2E39] bg-[#161A25] p-0.5">
          {STAGES.map((stage) => {
            const count =
              stage === "all"
                ? strategies.length
                : strategies.filter((s) => s.stage === stage).length;
            return (
              <button
                key={stage}
                type="button"
                onClick={() => setStageFilter(stage)}
                className={cn(
                  "hx-btn rounded px-2.5 py-1 text-[11px] font-medium capitalize",
                  stageFilter === stage
                    ? "bg-[#2A2E39] text-[#F0F3FA]"
                    : "text-[#787B86] hover:text-[#D1D4DC]"
                )}
              >
                {stage} <span className="ml-0.5 font-mono text-[10px] text-[#787B86]">{count}</span>
              </button>
            );
          })}
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded border border-[#F23645]/50 bg-[#F23645]/10 px-3 py-2 font-mono text-[11px] text-[#F23645]"
        >
          {error}
        </div>
      )}

      {/* Strategy Registry Table */}
      <section className="overflow-hidden rounded border border-[#2A2E39] bg-[#161A25]">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[12px]">
            <thead className="border-b border-[#2A2E39] bg-[#131722] font-mono text-[10px] uppercase tracking-wider text-[#787B86]">
              <tr>
                <th className="px-4 py-2.5 font-medium">Strategy</th>
                <th className="px-4 py-2.5 font-medium">Stage</th>
                <th className="px-4 py-2.5 font-medium">Paper Soak</th>
                <th className="px-4 py-2.5 font-medium">Parameters</th>
                <th className="px-4 py-2.5 text-right font-medium">Active</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#2A2E39]/60">
              {visible.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-6 text-center text-[#787B86]">
                    {strategies.length === 0
                      ? "Start the FastAPI backend to load registered strategies."
                      : `No strategies currently in stage “${stageFilter}”.`}
                  </td>
                </tr>
              ) : (
                visible.map((s) => {
                  const pct = Math.min(100, (s.paper_days / 30) * 100);
                  return (
                    <tr key={s.id} className="hx-row hover:bg-[#1E222D]">
                      <td className="px-4 py-2.5">
                        <div className="font-medium text-[#F0F3FA]">{s.name}</div>
                        <div className="font-mono text-[10px] text-[#787B86]">{s.id}</div>
                      </td>
                      <td className="px-4 py-2.5">
                        <span className="rounded border border-[#363A45] bg-[#131722] px-2 py-0.5 font-mono text-[10px] uppercase text-[#B2B5BE]">
                          {s.stage}
                        </span>
                      </td>
                      <td className="px-4 py-2.5">
                        <div className="flex items-center gap-2">
                          <div className="h-1 w-20 overflow-hidden rounded-full bg-[#2A2E39]">
                            <div
                              className={cn(
                                "h-full rounded-full",
                                s.paper_days >= 30 ? "bg-[#089981]" : "bg-[#2962FF]"
                              )}
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                          <span className="font-mono text-[11px] tabular-nums text-[#B2B5BE]">
                            {s.paper_days}/30d
                          </span>
                        </div>
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[11px] text-[#787B86]">
                        {Object.entries(s.params)
                          .map(([k, v]) => `${k}=${JSON.stringify(v)}`)
                          .join(" · ")}
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        <div className="inline-flex items-center justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => {
                              setEvalId(s.id);
                              setReport(null);
                            }}
                            className="hx-btn rounded px-2 py-0.5 font-mono text-[10px] text-[#787B86] hover:bg-[#2A2E39] hover:text-[#F0F3FA]"
                          >
                            Evaluate
                          </button>
                          <button
                            type="button"
                            role="switch"
                            aria-checked={s.enabled}
                            aria-label={`Toggle ${s.name}`}
                            onClick={() => onToggle(s)}
                            className={cn(
                              "hx-btn relative inline-flex h-5 w-9 shrink-0 items-center rounded-full border p-0.5",
                              s.enabled
                                ? "border-[#2962FF] bg-[#2962FF]"
                                : "border-[#363A45] bg-[#131722]"
                            )}
                          >
                            <span
                              className={cn(
                                "h-3.5 w-3.5 rounded-full bg-[#F0F3FA] transition-transform duration-150",
                                s.enabled ? "translate-x-4" : "translate-x-0"
                              )}
                            />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* Interactive Promotion Gate Evaluator */}
      <section className="grid gap-4 lg:grid-cols-[1fr_380px]">
        <form
          onSubmit={handleEvaluate}
          className="rounded border border-[#2A2E39] bg-[#161A25] p-4"
        >
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-[12px] font-semibold text-[#F0F3FA]">
                Phase 9 Promotion Gate Evaluator
              </h2>
              <p className="text-[11px] text-[#787B86]">
                Tests all 7 mandatory criteria via <code className="font-mono text-[#B2B5BE]">POST /api/v1/promotion/evaluate</code>.
              </p>
            </div>
            <button
              type="submit"
              disabled={evalBusy}
              className="hx-btn h-8 rounded bg-[#2962FF] px-3 text-[12px] font-medium text-white hover:bg-[#1E53E5] disabled:opacity-50"
            >
              {evalBusy ? "Evaluating…" : "Evaluate Gate"}
            </button>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <label className="block text-[11px] text-[#787B86]">
              Strategy ID
              <select
                value={evalId}
                onChange={(e) => setEvalId(e.target.value)}
                className="mt-1 h-8 w-full rounded border border-[#363A45] bg-[#131722] px-2 font-mono text-[12px] text-[#F0F3FA]"
              >
                {(strategies.length ? strategies : [{ id: "ts_momentum", name: "Time-Series Momentum" }]).map(
                  (s) => (
                    <option key={s.id} value={s.id}>
                      {s.id}
                    </option>
                  )
                )}
              </select>
            </label>

            <label className="block text-[11px] text-[#787B86]">
              OOS Sharpe (after costs)
              <input
                type="number"
                step="0.01"
                value={oosSharpe}
                onChange={(e) => setOosSharpe(e.target.value)}
                className="mt-1 h-8 w-full rounded border border-[#363A45] bg-[#131722] px-2 font-mono text-[12px] text-[#F0F3FA] tabular-nums"
              />
            </label>

            <label className="block text-[11px] text-[#787B86]">
              Deflated Sharpe (0–1)
              <input
                type="number"
                step="0.01"
                value={dsr}
                onChange={(e) => setDsr(e.target.value)}
                className="mt-1 h-8 w-full rounded border border-[#363A45] bg-[#131722] px-2 font-mono text-[12px] text-[#F0F3FA] tabular-nums"
              />
            </label>

            <label className="block text-[11px] text-[#787B86]">
              PBO (0–1)
              <input
                type="number"
                step="0.01"
                value={pbo}
                onChange={(e) => setPbo(e.target.value)}
                className="mt-1 h-8 w-full rounded border border-[#363A45] bg-[#131722] px-2 font-mono text-[12px] text-[#F0F3FA] tabular-nums"
              />
            </label>

            <label className="block text-[11px] text-[#787B86]">
              Monte Carlo p95 DD (0–1)
              <input
                type="number"
                step="0.01"
                value={mcDd}
                onChange={(e) => setMcDd(e.target.value)}
                className="mt-1 h-8 w-full rounded border border-[#363A45] bg-[#131722] px-2 font-mono text-[12px] text-[#F0F3FA] tabular-nums"
              />
            </label>

            <label className="block text-[11px] text-[#787B86]">
              Paper Trading Days
              <input
                type="number"
                min="0"
                step="1"
                value={paperDays}
                onChange={(e) => setPaperDays(e.target.value)}
                className="mt-1 h-8 w-full rounded border border-[#363A45] bg-[#131722] px-2 font-mono text-[12px] text-[#F0F3FA] tabular-nums"
              />
            </label>
          </div>

          <div className="mt-3 flex flex-wrap gap-4 border-t border-[#2A2E39] pt-3 text-[12px] text-[#D1D4DC]">
            <label className="flex cursor-pointer items-center gap-2">
              <input
                type="checkbox"
                checked={holdoutPassed}
                onChange={(e) => setHoldoutPassed(e.target.checked)}
                className="h-3.5 w-3.5 accent-[#2962FF]"
              />
              <span>Holdout passed &amp; logged</span>
            </label>
            <label className="flex cursor-pointer items-center gap-2">
              <input
                type="checkbox"
                checked={paperInRange}
                onChange={(e) => setPaperInRange(e.target.checked)}
                className="h-3.5 w-3.5 accent-[#2962FF]"
              />
              <span>Paper results in expected range</span>
            </label>
            <label className="flex cursor-pointer items-center gap-2">
              <input
                type="checkbox"
                checked={signedOff}
                onChange={(e) => setSignedOff(e.target.checked)}
                className="h-3.5 w-3.5 accent-[#2962FF]"
              />
              <span>User sign-off</span>
            </label>
          </div>
        </form>

        <div className="rounded border border-[#2A2E39] bg-[#161A25] p-4">
          <div className="flex items-center justify-between border-b border-[#2A2E39] pb-2.5">
            <h2 className="text-[11px] font-semibold uppercase tracking-wider text-[#B2B5BE]">
              Gate Checklist
            </h2>
            {report && (
              <span
                className={cn(
                  "font-mono text-[10px] font-semibold uppercase",
                  report.passed ? "text-[#089981]" : "text-[#F23645]"
                )}
              >
                {report.passed ? `PASS · ${report.stage}` : "BLOCKED · PAPER ONLY"}
              </span>
            )}
          </div>

          <ul className="mt-3 space-y-2 text-[11px]">
            {Object.entries(CHECK_LABELS).map(([key, label]) => {
              const checked = report?.checks[key];
              return (
                <li key={key} className="flex items-start gap-2">
                  {checked === true ? (
                    <CheckCircle2
                      className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#089981]"
                      aria-hidden="true"
                    />
                  ) : checked === false ? (
                    <XCircle
                      className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#F23645]"
                      aria-hidden="true"
                    />
                  ) : (
                    <span
                      className="mt-0.5 inline-block h-3.5 w-3.5 shrink-0 rounded-full border border-[#363A45]"
                      aria-hidden="true"
                    />
                  )}
                  <span
                    className={cn(
                      checked === true
                        ? "text-[#F0F3FA]"
                        : checked === false
                          ? "text-[#F23645]"
                          : "text-[#B2B5BE]"
                    )}
                  >
                    {label}
                  </span>
                </li>
              );
            })}
          </ul>

          {report && (
            <div className="mt-3 border-t border-[#2A2E39] pt-2.5 font-mono text-[11px] text-[#B2B5BE]">
              Recommended initial size:{" "}
              <span className="font-semibold text-[#F0F3FA]">
                {(report.recommended_size_fraction * 100).toFixed(0)}%
              </span>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
