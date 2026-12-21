"use client";

import { useEffect, useState } from "react";
import { ApiHealthPanel } from "@/components/ApiHealthPanel";
import { fetchOverview, type OverviewData } from "@/lib/api";

export default function OverviewPage() {
  const [data, setData] = useState<OverviewData | null>(null);

  useEffect(() => {
    fetchOverview()
      .then(setData)
      .catch(() => {});
  }, []);

  const equity = data ? `$${data.equity.toLocaleString("en-US", { minimumFractionDigits: 2 })}` : "—";
  const pnl = data ? `${data.today_pnl >= 0 ? "+" : ""}$${data.today_pnl.toFixed(2)}` : "—";
  const exp = data ? `${(data.gross_exposure_pct * 100).toFixed(1)}%` : "—";

  const meters = [
    { label: "Gross Exposure", value: data?.gross_exposure_pct ?? 0, limit: data?.risk_limits.max_gross_exposure_pct ?? 1 },
    { label: "Max Position Cap", value: 0, limit: data?.risk_limits.max_position_pct ?? 0.2 },
    { label: "Daily Loss Limit", value: 0, limit: data?.risk_limits.max_daily_loss_pct ?? 0.02 },
    { label: "Drawdown Kill Switch", value: 0, limit: data?.risk_limits.max_drawdown_pct ?? 0.1 },
  ];

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div className="flex items-end justify-between">
        <div>
          <h1 className="text-lg font-semibold tracking-tight text-zinc-50">Overview</h1>
          <p className="mt-1 text-xs text-zinc-400">
            Paper trading by default. Every order passes the deterministic risk engine.
          </p>
        </div>
        {data?.demo_mode && (
          <span className="rounded border border-zinc-700 bg-zinc-900 px-2 py-0.5 font-mono text-[10px] text-zinc-400">
            DEMO SNAPSHOT
          </span>
        )}
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[
          { label: "Equity", value: equity },
          { label: "Today P&L", value: pnl },
          { label: "Gross Exposure", value: exp },
          { label: "Open Positions", value: String(data?.positions.length ?? 0) },
        ].map((metric) => (
          <div key={metric.label} className="rounded border border-[#23232a] bg-[#0f0f12] p-4">
            <div className="text-[11px] uppercase tracking-wider text-zinc-500">{metric.label}</div>
            <div className="mt-1.5 font-mono text-xl font-semibold tabular-nums text-zinc-100">
              {metric.value}
            </div>
          </div>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded border border-[#23232a] bg-[#0f0f12] p-4">
          <div className="text-xs font-medium uppercase tracking-wider text-zinc-400">
            Risk Limit Meters
          </div>
          <div className="mt-3 space-y-3">
            {meters.map((m) => {
              const pct = Math.min(100, m.limit > 0 ? (m.value / m.limit) * 100 : 0);
              return (
                <div key={m.label}>
                  <div className="flex justify-between font-mono text-[11px]">
                    <span className="text-zinc-300">{m.label}</span>
                    <span className="tabular-nums text-zinc-400">
                      {(m.value * 100).toFixed(1)}% / {(m.limit * 100).toFixed(1)}%
                    </span>
                  </div>
                  <div className="mt-1 h-1.5 rounded bg-zinc-800">
                    <div
                      className="h-1.5 rounded bg-emerald-500"
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="rounded border border-[#23232a] bg-[#0f0f12] p-4">
          <div className="text-xs font-medium uppercase tracking-wider text-zinc-400">
            Daily AI Briefing
          </div>
          <p className="mt-3 text-xs leading-relaxed text-zinc-300">
            {data?.briefing ??
              "Start the FastAPI server (`docker compose up`) to load live risk status and briefing."}
          </p>
          <p className="mt-3 font-mono text-[10px] text-zinc-500">
            Reminder: LLMs produce structured features and explanations only — never orders.
          </p>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded border border-[#23232a] bg-[#0f0f12]">
          <div className="border-b border-[#23232a] px-4 py-2.5 text-xs font-medium uppercase tracking-wider text-zinc-400">
            Positions
          </div>
          <div className="p-4 font-mono text-xs text-zinc-500">
            {data && data.positions.length > 0
              ? `${data.positions.length} open position(s)`
              : "No open positions."}
          </div>
        </div>
        <div className="rounded border border-[#23232a] bg-[#0f0f12]">
          <div className="border-b border-[#23232a] px-4 py-2.5 text-xs font-medium uppercase tracking-wider text-zinc-400">
            Recent Fills
          </div>
          <div className="p-4 font-mono text-xs text-zinc-500">
            {data && data.recent_fills.length > 0
              ? `${data.recent_fills.length} fill(s)`
              : "No recent fills."}
          </div>
        </div>
      </div>

      <ApiHealthPanel />
    </div>
  );
}
