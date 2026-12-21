"use client";

import { useEffect, useState } from "react";
import { fetchStrategies, toggleStrategy, type StrategyInfo } from "@/lib/api";

export default function StrategiesPage() {
  const [strategies, setStrategies] = useState<StrategyInfo[]>([]);
  const [error, setError] = useState<string | null>(null);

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

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div>
        <h1 className="text-lg font-semibold tracking-tight text-zinc-50">Strategies</h1>
        <p className="mt-1 text-xs text-zinc-400">
          Pipeline progression: research → validated → paper (≥ 30 trading days) → live.
        </p>
      </div>

      {error && (
        <div className="rounded border border-amber-500/40 bg-amber-500/10 p-3 font-mono text-xs text-amber-200">
          {error}
        </div>
      )}

      <div className="overflow-x-auto rounded border border-[#23232a] bg-[#0f0f12]">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-[#23232a] font-mono text-[10px] uppercase text-zinc-500">
            <tr>
              <th className="px-4 py-2.5">Strategy</th>
              <th className="px-4 py-2.5">Stage</th>
              <th className="px-4 py-2.5">Paper Days</th>
              <th className="px-4 py-2.5">Parameters</th>
              <th className="px-4 py-2.5 text-right">Enabled</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#23232a]">
            {strategies.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center font-mono text-zinc-500">
                  Start the API service to manage registered strategies.
                </td>
              </tr>
            ) : (
              strategies.map((s) => (
                <tr key={s.id} className="hover:bg-zinc-900/50">
                  <td className="px-4 py-2.5">
                    <div className="font-medium text-zinc-100">{s.name}</div>
                    <div className="font-mono text-[10px] text-zinc-500">{s.id}</div>
                  </td>
                  <td className="px-4 py-2.5">
                    <span className="rounded border border-[#2c2c35] bg-zinc-900 px-2 py-0.5 font-mono text-[10px] uppercase text-zinc-300">
                      {s.stage}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 font-mono tabular-nums text-zinc-300">
                    {s.paper_days} / 30
                  </td>
                  <td className="px-4 py-2.5 font-mono text-[11px] text-zinc-400">
                    {JSON.stringify(s.params)}
                  </td>
                  <td className="px-4 py-2.5 text-right">
                    <button
                      type="button"
                      onClick={() => onToggle(s)}
                      className={`rounded border px-2.5 py-1 font-mono text-[10px] font-semibold ${
                        s.enabled
                          ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                          : "border-[#2c2c35] bg-zinc-900 text-zinc-500"
                      }`}
                    >
                      {s.enabled ? "ON" : "OFF"}
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
