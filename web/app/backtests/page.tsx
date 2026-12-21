"use client";

import { useEffect, useState } from "react";
import { fetchBacktests, launchBacktest, type BacktestRun } from "@/lib/api";

export default function BacktestsPage() {
  const [runs, setRuns] = useState<BacktestRun[]>([]);
  const [strategyId, setStrategyId] = useState("ts_momentum");
  const [symbol, setSymbol] = useState("SPY");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchBacktests()
      .then((res) => setRuns(res.runs))
      .catch(() => {});
  }, []);

  async function handleRun() {
    setBusy(true);
    setError(null);
    try {
      const run = await launchBacktest(strategyId, symbol, 360);
      setRuns((prev) => [run, ...prev]);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to run backtest");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div>
        <h1 className="text-lg font-semibold tracking-tight text-zinc-50">Backtests</h1>
        <p className="mt-1 text-xs text-zinc-400">
          Launch event-driven runs with next-bar fills, realistic costs, and Deflated Sharpe
          validation scorecards.
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-3 rounded border border-[#23232a] bg-[#0f0f12] p-4 text-xs">
        <select
          value={strategyId}
          onChange={(e) => setStrategyId(e.target.value)}
          className="rounded border border-[#23232a] bg-[#09090b] px-2.5 py-1.5 font-mono text-zinc-100"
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
          className="w-24 rounded border border-[#23232a] bg-[#09090b] px-2.5 py-1.5 font-mono text-zinc-100"
          aria-label="Symbol"
        />
        <button
          type="button"
          disabled={busy}
          onClick={handleRun}
          className="rounded border border-emerald-500/50 bg-emerald-500/15 px-3 py-1.5 font-mono font-semibold text-emerald-200 hover:bg-emerald-500/25 disabled:opacity-50"
        >
          {busy ? "Running..." : "Run Backtest"}
        </button>
        <span className="font-mono text-[10px] text-zinc-500">
          Uses demo series when store Parquet is empty.
        </span>
      </div>

      {error && (
        <div className="rounded border border-rose-500/40 bg-rose-500/10 p-3 font-mono text-xs text-rose-200">
          {error}
        </div>
      )}

      <div className="overflow-x-auto rounded border border-[#23232a] bg-[#0f0f12]">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-[#23232a] font-mono text-[10px] uppercase text-zinc-500">
            <tr>
              <th className="px-4 py-2.5">Strategy</th>
              <th className="px-4 py-2.5">Symbol</th>
              <th className="px-4 py-2.5 text-right">Return</th>
              <th className="px-4 py-2.5 text-right">Sharpe</th>
              <th className="px-4 py-2.5 text-right">DSR</th>
              <th className="px-4 py-2.5 text-right">Max DD</th>
              <th className="px-4 py-2.5 text-right">Costs</th>
              <th className="px-4 py-2.5 text-right">Trades</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#23232a] font-mono tabular-nums">
            {runs.length === 0 ? (
              <tr>
                <td colSpan={8} className="px-4 py-6 text-center text-zinc-500">
                  No backtest runs yet. Click Run Backtest to execute a simulation.
                </td>
              </tr>
            ) : (
              runs.map((r, i) => (
                <tr key={`${r.created_at}-${i}`} className="hover:bg-zinc-900/50">
                  <td className="px-4 py-2 text-zinc-200">{r.strategy_id}</td>
                  <td className="px-4 py-2 text-zinc-400">{r.symbol}</td>
                  <td
                    className={`px-4 py-2 text-right ${
                      r.metrics.total_return >= 0 ? "text-emerald-400" : "text-rose-400"
                    }`}
                  >
                    {(r.metrics.total_return * 100).toFixed(2)}%
                  </td>
                  <td className="px-4 py-2 text-right text-zinc-100">
                    {r.metrics.sharpe.toFixed(2)}
                  </td>
                  <td
                    className={`px-4 py-2 text-right ${
                      r.dsr >= 0.95 ? "text-emerald-400" : "text-amber-300"
                    }`}
                  >
                    {r.dsr.toFixed(3)}
                  </td>
                  <td className="px-4 py-2 text-right text-rose-400">
                    {(r.metrics.max_drawdown * 100).toFixed(2)}%
                  </td>
                  <td className="px-4 py-2 text-right text-zinc-400">
                    ${r.metrics.total_costs.toFixed(2)}
                  </td>
                  <td className="px-4 py-2 text-right text-zinc-300">{r.metrics.total_trades}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
