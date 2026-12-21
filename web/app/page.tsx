"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { ArrowRight, CandlestickChart, FlaskConical } from "lucide-react";
import { ApiHealthPanel } from "@/components/ApiHealthPanel";
import { EquityCurveChart } from "@/components/EquityCurveChart";
import { Sparkline } from "@/components/Sparkline";
import {
  fetchBacktests,
  fetchMacro,
  fetchOverview,
  fetchStrategies,
  fetchWatchlist,
  type BacktestRun,
  type MacroResponse,
  type OverviewData,
  type StrategyInfo,
  type WatchlistItem,
} from "@/lib/api";
import {
  cn,
  fmtCurrency,
  fmtPct,
  fmtPrice,
  fmtSignedCurrency,
  fmtSignedPct,
} from "@/lib/format";

export default function OverviewPage() {
  const [data, setData] = useState<OverviewData | null>(null);
  const [watchlist, setWatchlist] = useState<WatchlistItem[]>([]);
  const [runs, setRuns] = useState<BacktestRun[]>([]);
  const [strategies, setStrategies] = useState<StrategyInfo[]>([]);
  const [macro, setMacro] = useState<MacroResponse | null>(null);
  const [curveSource, setCurveSource] = useState<"paper" | "backtest">("paper");

  useEffect(() => {
    fetchOverview()
      .then(setData)
      .catch(() => {});
    fetchWatchlist()
      .then((res) => setWatchlist(res.items))
      .catch(() => {});
    fetchBacktests()
      .then((res) => setRuns(res.runs))
      .catch(() => {});
    fetchStrategies()
      .then((res) => setStrategies(res.strategies))
      .catch(() => {});
    fetchMacro()
      .then(setMacro)
      .catch(() => {});
  }, []);

  const paperBaseline = useMemo(() => {
    const startEq = data?.equity ?? 100_000;
    const now = Date.now();
    return Array.from({ length: 30 }, (_, i) => ({
      timestamp: new Date(now - (29 - i) * 86_400_000).toISOString(),
      equity: startEq,
    }));
  }, [data?.equity]);

  const latestRun = runs[0] ?? null;
  const activeStrategies = strategies.filter((s) => s.enabled).length;

  const meters = [
    {
      label: "Gross Exposure",
      value: data?.gross_exposure_pct ?? 0,
      limit: data?.risk_limits.max_gross_exposure_pct ?? 1,
    },
    {
      label: "Max Position Cap",
      value: 0,
      limit: data?.risk_limits.max_position_pct ?? 0.2,
    },
    {
      label: "Daily Loss Limit",
      value: 0,
      limit: data?.risk_limits.max_daily_loss_pct ?? 0.02,
    },
    {
      label: "Drawdown Kill Switch",
      value: 0,
      limit: data?.risk_limits.max_drawdown_pct ?? 0.1,
    },
  ];

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4">
      {/* Compact Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-[16px] font-semibold tracking-tight text-[#F0F3FA]">
              Overview
            </h1>
            {data?.demo_mode && (
              <span className="rounded border border-[#2A2E39] bg-[#161A25] px-1.5 py-0.5 font-mono text-[10px] font-medium tracking-wider text-[#B2B5BE]">
                DEMO SNAPSHOT
              </span>
            )}
          </div>
          <p className="mt-0.5 text-[12px] text-[#787B86]">
            Paper ledger active by default. Deterministic risk checks gate every order.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Link
            href="/chart"
            className="hx-btn inline-flex h-8 items-center gap-1.5 rounded border border-[#363A45] bg-[#161A25] px-3 text-[12px] font-medium text-[#D1D4DC] hover:bg-[#1E222D] hover:text-[#F0F3FA]"
          >
            <CandlestickChart className="h-3.5 w-3.5" strokeWidth={1.6} aria-hidden="true" />
            <span>Open Chart</span>
          </Link>
          <Link
            href="/backtests"
            className="hx-btn inline-flex h-8 items-center gap-1.5 rounded bg-[#2962FF] px-3 text-[12px] font-medium text-white hover:bg-[#1E53E5]"
          >
            <FlaskConical className="h-3.5 w-3.5" strokeWidth={1.6} aria-hidden="true" />
            <span>Run Backtest</span>
          </Link>
        </div>
      </div>

      {/* Market Ticker Strip */}
      {watchlist.length > 0 && (
        <div className="flex gap-px overflow-x-auto rounded border border-[#2A2E39] bg-[#2A2E39]">
          {watchlist.slice(0, 8).map((item) => {
            const up = item.change_pct >= 0;
            return (
              <Link
                key={item.symbol}
                href={`/chart?symbol=${encodeURIComponent(item.symbol)}`}
                className="hx-row flex min-w-[148px] flex-1 items-center justify-between gap-2 bg-[#161A25] px-3 py-2 hover:bg-[#1E222D]"
              >
                <div className="min-w-0">
                  <div className="font-mono text-[11px] font-semibold text-[#F0F3FA]">
                    {item.symbol}
                  </div>
                  <div className="flex items-center gap-1.5 font-mono text-[10px] tabular-nums">
                    <span className="text-[#D1D4DC]">{fmtPrice(item.last)}</span>
                    <span className={up ? "text-[#089981]" : "text-[#F23645]"}>
                      {fmtSignedPct(item.change_pct)}
                    </span>
                  </div>
                </div>
                <Sparkline values={item.sparkline} positive={up} width={44} height={18} />
              </Link>
            );
          })}
        </div>
      )}

      {/* Flat Hairline KPI Strip */}
      <div className="grid grid-cols-2 gap-px overflow-hidden rounded border border-[#2A2E39] bg-[#2A2E39] lg:grid-cols-5">
        <div className="bg-[#161A25] px-4 py-3">
          <div className="text-[10px] font-medium uppercase tracking-wider text-[#787B86]">
            Paper Equity
          </div>
          <div className="mt-1 font-mono text-[18px] font-semibold tabular-nums text-[#F0F3FA]">
            {data ? fmtCurrency(data.equity) : "—"}
          </div>
        </div>
        <div className="bg-[#161A25] px-4 py-3">
          <div className="text-[10px] font-medium uppercase tracking-wider text-[#787B86]">
            Today P&amp;L
          </div>
          <div
            className={cn(
              "mt-1 font-mono text-[18px] font-semibold tabular-nums",
              data && data.today_pnl > 0
                ? "text-[#089981]"
                : data && data.today_pnl < 0
                  ? "text-[#F23645]"
                  : "text-[#F0F3FA]"
            )}
          >
            {data ? fmtSignedCurrency(data.today_pnl) : "—"}
          </div>
        </div>
        <div className="bg-[#161A25] px-4 py-3">
          <div className="text-[10px] font-medium uppercase tracking-wider text-[#787B86]">
            Gross Exposure
          </div>
          <div className="mt-1 font-mono text-[18px] font-semibold tabular-nums text-[#F0F3FA]">
            {data ? fmtPct(data.gross_exposure_pct, 1) : "—"}
          </div>
        </div>
        <div className="bg-[#161A25] px-4 py-3">
          <div className="text-[10px] font-medium uppercase tracking-wider text-[#787B86]">
            Open Positions
          </div>
          <div className="mt-1 font-mono text-[18px] font-semibold tabular-nums text-[#F0F3FA]">
            {data ? data.positions.length : "—"}
          </div>
        </div>
        <div className="col-span-2 bg-[#161A25] px-4 py-3 lg:col-span-1">
          <div className="text-[10px] font-medium uppercase tracking-wider text-[#787B86]">
            Enabled Strategies
          </div>
          <div className="mt-1 font-mono text-[18px] font-semibold tabular-nums text-[#F0F3FA]">
            {strategies.length ? `${activeStrategies} / ${strategies.length}` : "—"}
          </div>
        </div>
      </div>

      {/* Main Chart + Risk/Briefing Split */}
      <div className="grid gap-4 lg:grid-cols-[1fr_340px]">
        <section className="overflow-hidden rounded border border-[#2A2E39] bg-[#131722]">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#2A2E39] bg-[#161A25] px-4 py-2">
            <h2 className="text-[11px] font-semibold uppercase tracking-wider text-[#B2B5BE]">
              {curveSource === "backtest" && latestRun
                ? `Latest Backtest · ${latestRun.strategy_id} (${latestRun.symbol})`
                : "Paper Account Equity Curve"}
            </h2>
            <div className="flex items-center gap-1 rounded border border-[#2A2E39] bg-[#131722] p-0.5">
              <button
                type="button"
                onClick={() => setCurveSource("paper")}
                className={cn(
                  "hx-btn rounded px-2 py-0.5 text-[10px] font-medium",
                  curveSource === "paper"
                    ? "bg-[#2A2E39] text-[#F0F3FA]"
                    : "text-[#787B86] hover:text-[#D1D4DC]"
                )}
              >
                Paper Ledger
              </button>
              <button
                type="button"
                disabled={!latestRun}
                onClick={() => setCurveSource("backtest")}
                className={cn(
                  "hx-btn rounded px-2 py-0.5 text-[10px] font-medium disabled:opacity-40",
                  curveSource === "backtest"
                    ? "bg-[#2A2E39] text-[#F0F3FA]"
                    : "text-[#787B86] hover:text-[#D1D4DC]"
                )}
              >
                Latest Backtest
              </button>
            </div>
          </div>

          {curveSource === "backtest" && latestRun ? (
            <EquityCurveChart
              equity={latestRun.equity_curve}
              benchmark={latestRun.benchmark_curve}
              drawdown={latestRun.drawdown_curve}
              height={296}
              label={`${latestRun.strategy_id}`}
            />
          ) : (
            <EquityCurveChart
              equity={paperBaseline}
              height={296}
              label="Paper Ledger (flat — no broker fills yet)"
            />
          )}
        </section>

        <div className="flex flex-col gap-4">
          <section className="rounded border border-[#2A2E39] bg-[#161A25] p-4">
            <div className="flex items-center justify-between">
              <h2 className="text-[11px] font-semibold uppercase tracking-wider text-[#B2B5BE]">
                Risk Limit Meters
              </h2>
              <Link
                href="/settings"
                className="text-[11px] text-[#787B86] hover:text-[#2962FF]"
              >
                Configure
              </Link>
            </div>
            <div className="mt-3 space-y-3">
              {meters.map((m) => {
                const pct = Math.min(100, m.limit > 0 ? (m.value / m.limit) * 100 : 0);
                const barColor =
                  pct >= 85 ? "bg-[#F23645]" : pct >= 60 ? "bg-[#D97706]" : "bg-[#089981]";
                return (
                  <div key={m.label}>
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="text-[#D1D4DC]">{m.label}</span>
                      <span className="font-mono tabular-nums text-[#787B86]">
                        {(m.value * 100).toFixed(1)}% / {(m.limit * 100).toFixed(1)}%
                      </span>
                    </div>
                    <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-[#2A2E39]">
                      <div className={cn("h-full rounded-full", barColor)} style={{ width: `${pct}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
          </section>

          <section className="flex-1 rounded border border-[#2A2E39] bg-[#161A25] p-4">
            <div className="flex items-center justify-between">
              <h2 className="text-[11px] font-semibold uppercase tracking-wider text-[#B2B5BE]">
                Daily AI Briefing
              </h2>
              <Link
                href="/ai"
                className="inline-flex items-center gap-0.5 text-[11px] text-[#787B86] hover:text-[#2962FF]"
              >
                Open <ArrowRight className="h-3 w-3" aria-hidden="true" />
              </Link>
            </div>
            <p className="mt-2.5 text-[12px] leading-relaxed text-[#D1D4DC]">
              {data?.briefing ??
                "Connect to the FastAPI backend to load live risk status and briefing."}
            </p>
            <p className="mt-3 border-t border-[#2A2E39] pt-2.5 text-[10px] text-[#787B86]">
              LLMs output validated JSON features and explanations only — never orders.
            </p>
            {macro && (macro.fear_greed || Object.keys(macro.fx_rates).length > 0) && (
              <div className="mt-3 space-y-1.5 border-t border-[#2A2E39] pt-2.5 font-mono text-[10px] tabular-nums">
                {macro.fear_greed && (
                  <div className="flex justify-between">
                    <span className="text-[#787B86]">Crypto F&amp;G (free live)</span>
                    <span
                      className={cn(
                        macro.fear_greed.value <= 30
                          ? "text-[#F23645]"
                          : macro.fear_greed.value >= 70
                            ? "text-[#089981]"
                            : "text-[#D1D4DC]"
                      )}
                    >
                      {macro.fear_greed.value} · {macro.fear_greed.classification}
                    </span>
                  </div>
                )}
                {Object.keys(macro.fx_rates).length > 0 && (
                  <div className="flex flex-wrap justify-between gap-x-2 text-[#B2B5BE]">
                    <span className="text-[#787B86]">FX (ECB)</span>
                    <span>
                      {Object.entries(macro.fx_rates)
                        .slice(0, 3)
                        .map(([k, v]) => `${k} ${v.toFixed(2)}`)
                        .join(" · ")}
                    </span>
                  </div>
                )}
              </div>
            )}
          </section>
        </div>
      </div>

      {/* Positions & Recent Fills Blotters */}
      <div className="grid gap-4 lg:grid-cols-2">
        <section className="overflow-hidden rounded border border-[#2A2E39] bg-[#161A25]">
          <div className="border-b border-[#2A2E39] px-4 py-2.5">
            <h2 className="text-[11px] font-semibold uppercase tracking-wider text-[#B2B5BE]">
              Open Positions
            </h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[12px]">
              <thead className="border-b border-[#2A2E39] bg-[#131722] font-mono text-[10px] uppercase tracking-wider text-[#787B86]">
                <tr>
                  <th className="px-4 py-2 font-medium">Symbol</th>
                  <th className="px-4 py-2 text-right font-medium">Qty</th>
                  <th className="px-4 py-2 text-right font-medium">Market Value</th>
                  <th className="px-4 py-2 text-right font-medium">Unreal. P&amp;L</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#2A2E39]/60 font-mono tabular-nums">
                {data && data.positions.length > 0 ? (
                  data.positions.map((pos) => (
                    <tr key={pos.symbol} className="hx-row hover:bg-[#1E222D]">
                      <td className="px-4 py-2 font-semibold text-[#F0F3FA]">{pos.symbol}</td>
                      <td className="px-4 py-2 text-right text-[#D1D4DC]">{pos.quantity}</td>
                      <td className="px-4 py-2 text-right text-[#D1D4DC]">
                        {fmtCurrency(pos.market_value)}
                      </td>
                      <td
                        className={cn(
                          "px-4 py-2 text-right",
                          pos.pnl >= 0 ? "text-[#089981]" : "text-[#F23645]"
                        )}
                      >
                        {fmtSignedCurrency(pos.pnl)}
                      </td>
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan={4} className="px-4 py-6 text-center font-sans text-[12px] text-[#787B86]">
                      No open positions. Connect Alpaca paper or ccxt sandbox keys in Settings.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>

        <section className="overflow-hidden rounded border border-[#2A2E39] bg-[#161A25]">
          <div className="border-b border-[#2A2E39] px-4 py-2.5">
            <h2 className="text-[11px] font-semibold uppercase tracking-wider text-[#B2B5BE]">
              Recent Fills
            </h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[12px]">
              <thead className="border-b border-[#2A2E39] bg-[#131722] font-mono text-[10px] uppercase tracking-wider text-[#787B86]">
                <tr>
                  <th className="px-4 py-2 font-medium">Symbol</th>
                  <th className="px-4 py-2 font-medium">Side</th>
                  <th className="px-4 py-2 text-right font-medium">Qty</th>
                  <th className="px-4 py-2 text-right font-medium">Fill Price</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#2A2E39]/60 font-mono tabular-nums">
                {data && data.recent_fills.length > 0 ? (
                  data.recent_fills.map((fill, i) => (
                    <tr key={`${fill.symbol}-${i}`} className="hx-row hover:bg-[#1E222D]">
                      <td className="px-4 py-2 font-semibold text-[#F0F3FA]">{fill.symbol}</td>
                      <td
                        className={cn(
                          "px-4 py-2 uppercase",
                          fill.side === "buy" ? "text-[#089981]" : "text-[#F23645]"
                        )}
                      >
                        {fill.side}
                      </td>
                      <td className="px-4 py-2 text-right text-[#D1D4DC]">{fill.quantity}</td>
                      <td className="px-4 py-2 text-right text-[#D1D4DC]">
                        {fmtPrice(fill.price)}
                      </td>
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan={4} className="px-4 py-6 text-center font-sans text-[12px] text-[#787B86]">
                      No live fills recorded yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <ApiHealthPanel />
    </div>
  );
}
