"use client";

import { useEffect, useRef, useState } from "react";
import {
  AreaSeries,
  ColorType,
  LineSeries,
  LineStyle,
  createChart,
  type UTCTimestamp,
} from "lightweight-charts";
import { fmtCurrency, fmtPct, toUnixSeconds } from "@/lib/format";

interface EquityPoint {
  timestamp: string;
  equity: number;
}

interface DrawdownPoint {
  timestamp: string;
  drawdown: number;
}

interface EquityCurveChartProps {
  equity: EquityPoint[];
  benchmark?: EquityPoint[];
  drawdown?: DrawdownPoint[];
  height?: number;
  label?: string;
}

function dedupAscending<T extends { time: UTCTimestamp }>(points: T[]): T[] {
  const sorted = [...points].sort((a, b) => Number(a.time) - Number(b.time));
  const out: T[] = [];
  for (const pt of sorted) {
    if (out.length > 0 && Number(out[out.length - 1].time) === Number(pt.time)) {
      out[out.length - 1] = pt;
    } else {
      out.push(pt);
    }
  }
  return out;
}

export function EquityCurveChart({
  equity,
  benchmark,
  drawdown,
  height = 280,
  label = "Equity",
}: EquityCurveChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [hover, setHover] = useState<{
    time: string;
    eq?: number;
    bench?: number;
    dd?: number;
  } | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || equity.length === 0) return;

    const lastEq = equity[equity.length - 1].equity;
    const firstEq = equity[0].equity;
    const isFlat = Math.abs(lastEq - firstEq) < 0.01;
    const lineColor = isFlat ? "#2962FF" : lastEq >= firstEq ? "#089981" : "#F23645";
    const topFill = isFlat
      ? "rgba(41, 98, 255, 0.14)"
      : lastEq >= firstEq
        ? "rgba(8, 153, 129, 0.16)"
        : "rgba(242, 54, 69, 0.16)";

    const chart = createChart(el, {
      layout: {
        background: { type: ColorType.Solid, color: "#131722" },
        textColor: "#B2B5BE",
        fontFamily: "var(--font-jetbrains-mono), ui-monospace, monospace",
        fontSize: 10,
      },
      grid: {
        vertLines: { color: "rgba(240, 243, 250, 0.05)" },
        horzLines: { color: "rgba(240, 243, 250, 0.05)" },
      },
      crosshair: {
        vertLine: { color: "#787B86", width: 1, style: LineStyle.Dashed },
        horzLine: { color: "#787B86", width: 1, style: LineStyle.Dashed },
      },
      rightPriceScale: {
        borderColor: "#2A2E39",
        scaleMargins: drawdown && drawdown.length > 0 ? { top: 0.08, bottom: 0.28 } : { top: 0.1, bottom: 0.1 },
      },
      timeScale: { borderColor: "#2A2E39", timeVisible: false },
      width: el.clientWidth,
      height,
    });

    const eqSeries = chart.addSeries(AreaSeries, {
      lineColor,
      topColor: topFill,
      bottomColor: "rgba(19, 23, 34, 0)",
      lineWidth: 2,
      priceFormat: { type: "price", precision: 0, minMove: 1 },
    });
    const eqData = dedupAscending(
      equity.map((p) => ({
        time: toUnixSeconds(p.timestamp) as UTCTimestamp,
        value: p.equity,
      }))
    );
    eqSeries.setData(eqData);

    const benchSeries =
      benchmark && benchmark.length > 0
        ? chart.addSeries(LineSeries, {
            color: "#787B86",
            lineWidth: 1,
            lineStyle: LineStyle.Dashed,
            priceFormat: { type: "price", precision: 0, minMove: 1 },
          })
        : null;
    if (benchSeries && benchmark) {
      benchSeries.setData(
        dedupAscending(
          benchmark.map((p) => ({
            time: toUnixSeconds(p.timestamp) as UTCTimestamp,
            value: p.equity,
          }))
        )
      );
    }

    const ddSeries =
      drawdown && drawdown.length > 0
        ? chart.addSeries(AreaSeries, {
            lineColor: "#F23645",
            topColor: "rgba(242, 54, 69, 0.0)",
            bottomColor: "rgba(242, 54, 69, 0.25)",
            lineWidth: 1,
            priceScaleId: "dd",
            priceFormat: {
              type: "custom",
              formatter: (v: number) => `${(v * 100).toFixed(1)}%`,
            },
          })
        : null;
    if (ddSeries && drawdown) {
      chart.priceScale("dd").applyOptions({
        scaleMargins: { top: 0.78, bottom: 0.02 },
        borderVisible: false,
      });
      ddSeries.setData(
        dedupAscending(
          drawdown.map((p) => ({
            time: toUnixSeconds(p.timestamp) as UTCTimestamp,
            value: p.drawdown,
          }))
        )
      );
    }

    chart.subscribeCrosshairMove((param) => {
      if (!param.time) {
        setHover(null);
        return;
      }
      const d = new Date(Number(param.time) * 1000).toISOString().slice(0, 10);
      const eqPoint = param.seriesData.get(eqSeries) as { value?: number } | undefined;
      const bPoint = benchSeries
        ? (param.seriesData.get(benchSeries) as { value?: number } | undefined)
        : undefined;
      const ddPoint = ddSeries
        ? (param.seriesData.get(ddSeries) as { value?: number } | undefined)
        : undefined;
      setHover({
        time: d,
        eq: eqPoint?.value,
        bench: bPoint?.value,
        dd: ddPoint?.value,
      });
    });

    chart.timeScale().fitContent();

    const ro = new ResizeObserver((entries) => {
      const width = entries[0]?.contentRect.width;
      if (width && width > 0) {
        chart.applyOptions({ width: Math.floor(width) });
      }
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
      chart.remove();
    };
  }, [equity, benchmark, drawdown, height]);

  const latestEq = equity[equity.length - 1];
  const latestBench = benchmark?.[benchmark.length - 1];
  const latestDd = drawdown?.[drawdown.length - 1];

  return (
    <div className="relative w-full overflow-hidden bg-[#131722]">
      <div className="pointer-events-none absolute left-3 top-2 z-10 flex flex-wrap items-center gap-x-3 gap-y-0.5 font-mono text-[11px] tabular-nums">
        <span className="font-sans text-[11px] font-medium text-[#B2B5BE]">{label}</span>
        <span className="text-[#F0F3FA]">
          {fmtCurrency(hover?.eq ?? latestEq?.equity ?? 0, 0)}
        </span>
        {benchmark && benchmark.length > 0 && (
          <span className="text-[#787B86]">
            BM{" "}
            <span className="text-[#B2B5BE]">
              {fmtCurrency(hover?.bench ?? latestBench?.equity ?? 0, 0)}
            </span>
          </span>
        )}
        {drawdown && drawdown.length > 0 && (
          <span className="text-[#787B86]">
            DD{" "}
            <span className="text-[#F23645]">
              {fmtPct(hover?.dd ?? latestDd?.drawdown ?? 0, 2)}
            </span>
          </span>
        )}
        {hover?.time && <span className="text-[#787B86]">{hover.time}</span>}
      </div>

      <div ref={containerRef} className="w-full" style={{ height }} />

      <div className="flex items-center justify-end border-t border-[#2A2E39] px-3 py-1 text-[10px] text-[#787B86]">
        <a
          href="https://www.tradingview.com/lightweight-charts/"
          target="_blank"
          rel="noreferrer"
          className="hover:text-[#D1D4DC]"
        >
          Lightweight Charts by TradingView (Apache-2.0)
        </a>
      </div>
    </div>
  );
}
