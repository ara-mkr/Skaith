"use client";

import { useEffect, useRef, useState } from "react";
import {
  CandlestickSeries,
  ColorType,
  HistogramSeries,
  LineSeries,
  createChart,
  createSeriesMarkers,
  type UTCTimestamp,
} from "lightweight-charts";
import { fetchBars, getWsUrl, type BarItem } from "@/lib/api";

function computeSma(bars: BarItem[], period: number) {
  const out: Array<{ time: UTCTimestamp; value: number }> = [];
  let sum = 0;
  for (let i = 0; i < bars.length; i += 1) {
    sum += bars[i].close;
    if (i >= period) {
      sum -= bars[i - period].close;
    }
    if (i >= period - 1) {
      out.push({ time: bars[i].time as UTCTimestamp, value: sum / period });
    }
  }
  return out;
}

export function TradingChart() {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [symbol, setSymbol] = useState("SPY");
  const [count, setCount] = useState(500);
  const [showSma, setShowSma] = useState(true);
  const [showSentiment, setShowSentiment] = useState(true);
  const [wsStatus, setWsStatus] = useState<"connecting" | "live" | "offline">("connecting");
  const [meta, setMeta] = useState<{ bars: number; renderMs: number; demo: boolean } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let ws: WebSocket | null = null;
    try {
      ws = new WebSocket(getWsUrl());
      ws.onopen = () => setWsStatus("live");
      ws.onclose = () => setWsStatus("offline");
      ws.onerror = () => setWsStatus("offline");
    } catch {
      setWsStatus("offline");
    }
    return () => ws?.close();
  }, []);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    let cancelled = false;
    setError(null);

    const chart = createChart(el, {
      layout: {
        background: { type: ColorType.Solid, color: "#0f0f12" },
        textColor: "#a1a1aa",
      },
      grid: {
        vertLines: { color: "#1c1c22" },
        horzLines: { color: "#1c1c22" },
      },
      rightPriceScale: { borderColor: "#23232a" },
      timeScale: { borderColor: "#23232a", timeVisible: true },
      width: el.clientWidth,
      height: 460,
    });

    const onResize = () => chart.applyOptions({ width: el.clientWidth });
    window.addEventListener("resize", onResize);

    fetchBars(symbol, count)
      .then((res) => {
        if (cancelled) return;
        const t0 = performance.now();
        const candles = chart.addSeries(CandlestickSeries, {
          upColor: "#10b981",
          downColor: "#f43f5e",
          borderVisible: false,
          wickUpColor: "#10b981",
          wickDownColor: "#f43f5e",
        });
        candles.setData(
          res.bars.map((b) => ({
            time: b.time as UTCTimestamp,
            open: b.open,
            high: b.high,
            low: b.low,
            close: b.close,
          }))
        );

        const volume = chart.addSeries(HistogramSeries, {
          priceFormat: { type: "volume" },
          priceScaleId: "",
        });
        volume.priceScale().applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } });
        volume.setData(
          res.bars.map((b) => ({
            time: b.time as UTCTimestamp,
            value: b.volume,
            color: b.close >= b.open ? "rgba(16,185,129,0.28)" : "rgba(244,63,94,0.28)",
          }))
        );

        if (showSma && res.bars.length >= 20) {
          const smaLine = chart.addSeries(LineSeries, {
            color: "#38bdf8",
            lineWidth: 1,
          });
          smaLine.setData(computeSma(res.bars, 20));
        }

        if (showSentiment && res.bars.length >= 20) {
          const sentLine = chart.addSeries(LineSeries, {
            color: "#a78bfa",
            lineWidth: 1,
            priceScaleId: "sent",
          });
          chart.priceScale("sent").applyOptions({
            scaleMargins: { top: 0.85, bottom: 0.02 },
          });
          sentLine.setData(
            res.bars.map((b, i) => ({
              time: b.time as UTCTimestamp,
              value: Math.sin(i / 18) * 0.6,
            }))
          );
        }

        if (res.bars.length > 40) {
          const entryBar = res.bars[Math.floor(res.bars.length * 0.35)];
          const exitBar = res.bars[Math.floor(res.bars.length * 0.7)];
          createSeriesMarkers(candles, [
            {
              time: entryBar.time as UTCTimestamp,
              position: "belowBar",
              color: "#10b981",
              shape: "arrowUp",
              text: "BUY (demo)",
            },
            {
              time: exitBar.time as UTCTimestamp,
              position: "aboveBar",
              color: "#f43f5e",
              shape: "arrowDown",
              text: "SELL (demo)",
            },
          ]);
        }

        chart.timeScale().fitContent();
        setMeta({
          bars: res.count,
          renderMs: Math.round(performance.now() - t0),
          demo: res.demo,
        });
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Failed to load bar series");
      });

    return () => {
      cancelled = true;
      window.removeEventListener("resize", onResize);
      chart.remove();
    };
  }, [symbol, count, showSma, showSentiment]);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-[#23232a] bg-[#0f0f12] p-3 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          {["SPY", "QQQ", "TLT", "BTC/USD"].map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => setSymbol(s)}
              className={`rounded border px-2.5 py-1 font-mono text-[11px] ${
                symbol === s
                  ? "border-emerald-500/50 bg-emerald-500/15 text-emerald-200"
                  : "border-[#23232a] text-zinc-400 hover:text-zinc-200"
              }`}
            >
              {s}
            </button>
          ))}
          <select
            value={count}
            onChange={(e) => setCount(Number(e.target.value))}
            aria-label="Bar count"
            className="rounded border border-[#23232a] bg-[#09090b] px-2 py-1 font-mono text-[11px] text-zinc-200"
          >
            <option value={500}>500 bars</option>
            <option value={5000}>5,000 bars</option>
            <option value={100000}>100,000 bars (stress test)</option>
          </select>
          <label className="flex items-center gap-1.5 text-zinc-400">
            <input type="checkbox" checked={showSma} onChange={(e) => setShowSma(e.target.checked)} />
            SMA 20
          </label>
          <label className="flex items-center gap-1.5 text-zinc-400">
            <input
              type="checkbox"
              checked={showSentiment}
              onChange={(e) => setShowSentiment(e.target.checked)}
            />
            AI Sentiment
          </label>
        </div>

        <div className="flex items-center gap-3 font-mono text-[10px]">
          {meta && (
            <span className="text-zinc-400">
              {meta.bars.toLocaleString()} bars · {meta.renderMs}ms
              {meta.demo ? " · DEMO DATA" : ""}
            </span>
          )}
          <span
            className={`rounded border px-2 py-0.5 ${
              wsStatus === "live"
                ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                : "border-zinc-700 bg-zinc-900 text-zinc-400"
            }`}
          >
            WS: {wsStatus.toUpperCase()}
          </span>
        </div>
      </div>

      {error && (
        <div className="rounded border border-amber-500/40 bg-amber-500/10 p-3 font-mono text-xs text-amber-200">
          {error}
        </div>
      )}

      <div className="overflow-hidden rounded border border-[#23232a] bg-[#0f0f12]">
        <div ref={containerRef} className="w-full" />
        <div className="flex items-center justify-between border-t border-[#23232a] px-3 py-1.5 text-[10px] text-zinc-500">
          <span>Demo overlays shown until broker/market store bars are pulled.</span>
          <a
            href="https://www.tradingview.com/lightweight-charts/"
            target="_blank"
            rel="noreferrer"
            className="text-zinc-400 underline hover:text-zinc-200"
          >
            Charting by TradingView (Apache-2.0)
          </a>
        </div>
      </div>
    </div>
  );
}
