"use client";

import { forwardRef, useEffect, useImperativeHandle, useMemo, useRef, useState } from "react";
import {
  AreaSeries,
  CandlestickSeries,
  ColorType,
  CrosshairMode,
  HistogramSeries,
  LineSeries,
  LineStyle,
  PriceScaleMode,
  createChart,
  createSeriesMarkers,
  type IChartApi,
  type IPriceLine,
  type ISeriesApi,
  type UTCTimestamp,
} from "lightweight-charts";
import { X } from "lucide-react";
import { fetchBars, type BarItem, type Timeframe } from "@/lib/api";
import {
  calcBollinger,
  calcEma,
  calcMacd,
  calcNormalizedCompare,
  calcRollingVwap,
  calcRsi,
  calcSma,
} from "@/lib/indicators";
import { cn, fmtPrice, fmtSignedPct, fmtVolume } from "@/lib/format";

export type ChartStyle = "candles" | "line" | "area";
export type ToolMode = "crosshair" | "hline";

export interface IndicatorState {
  sma20: boolean;
  ema50: boolean;
  ema200: boolean;
  bb: boolean;
  vwap: boolean;
  rsi: boolean;
  macd: boolean;
  sentiment: boolean;
  markers: boolean;
}

export interface UserLevel {
  id: string;
  price: number;
}

export interface ChartPaneHandle {
  zoom: (factor: number) => void;
  applyRange: (numBars: number | null) => void;
  getBars: () => BarItem[];
}

interface ChartPaneProps {
  paneId: string;
  symbol: string;
  timeframe: Timeframe;
  count: number;
  chartStyle: ChartStyle;
  indicators: IndicatorState;
  compareSymbol: string | null;
  logScale: boolean;
  magnet: boolean;
  toolMode: ToolMode;
  levels: UserLevel[];
  active: boolean;
  showActiveRing: boolean;
  onActivate: () => void;
  onAddLevel: (price: number) => void;
  onToggleIndicator: (key: keyof IndicatorState) => void;
  onClearCompare: () => void;
  onBarsLoaded?: (bars: BarItem[], renderMs: number, demo: boolean) => void;
}

interface HoverBar {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  change: number;
  changePct: number;
  sma20?: number;
  ema50?: number;
  ema200?: number;
  rsi?: number;
  macd?: number;
  comparePct?: number;
}

function formatAxisTime(ts: number, intraday: boolean): string {
  const iso = new Date(ts * 1000).toISOString();
  return intraday ? iso.slice(5, 16).replace("T", " ") : iso.slice(0, 10);
}

export const ChartPane = forwardRef<ChartPaneHandle, ChartPaneProps>(function ChartPane(
  {
    symbol,
    timeframe,
    count,
    chartStyle,
    indicators,
    compareSymbol,
    logScale,
    magnet,
    toolMode,
    levels,
    active,
    showActiveRing,
    onActivate,
    onAddLevel,
    onToggleIndicator,
    onClearCompare,
    onBarsLoaded,
  },
  ref
) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const primarySeriesRef = useRef<
    ISeriesApi<"Candlestick"> | ISeriesApi<"Line"> | ISeriesApi<"Area"> | null
  >(null);
  const priceLinesRef = useRef<Map<string, IPriceLine>>(new Map());
  const toolModeRef = useRef<ToolMode>(toolMode);
  const onAddLevelRef = useRef(onAddLevel);
  const onBarsLoadedRef = useRef(onBarsLoaded);

  toolModeRef.current = toolMode;
  onAddLevelRef.current = onAddLevel;
  onBarsLoadedRef.current = onBarsLoaded;

  const [bars, setBars] = useState<BarItem[]>([]);
  const [compareBars, setCompareBars] = useState<BarItem[]>([]);
  const [hoverBar, setHoverBar] = useState<HoverBar | null>(null);
  const [loading, setLoading] = useState(true);
  const [demo, setDemo] = useState(true);
  const [feedSource, setFeedSource] = useState("demo");
  const [error, setError] = useState<string | null>(null);

  useImperativeHandle(ref, () => ({
    zoom(factor: number) {
      const chart = chartRef.current;
      if (!chart) return;
      const range = chart.timeScale().getVisibleLogicalRange();
      if (!range) return;
      const center = (range.from + range.to) / 2;
      const half = ((range.to - range.from) / 2) * factor;
      chart.timeScale().setVisibleLogicalRange({ from: center - half, to: center + half });
    },
    applyRange(numBars: number | null) {
      const chart = chartRef.current;
      if (!chart || bars.length === 0) return;
      if (numBars === null || numBars >= bars.length) {
        chart.timeScale().fitContent();
        return;
      }
      chart.timeScale().setVisibleLogicalRange({
        from: Math.max(0, bars.length - numBars),
        to: bars.length + 2,
      });
    },
    getBars() {
      return bars;
    },
  }));

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetchBars(symbol, count, timeframe)
      .then((res) => {
        if (cancelled) return;
        setBars(res.bars);
        setDemo(res.demo);
        setFeedSource(res.source ?? (res.demo ? "demo" : "live"));
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Failed to load bar series");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [symbol, count, timeframe]);

  useEffect(() => {
    if (!compareSymbol || compareSymbol === symbol) {
      setCompareBars([]);
      return;
    }
    let cancelled = false;
    fetchBars(compareSymbol, count, timeframe)
      .then((res) => {
        if (!cancelled) setCompareBars(res.bars);
      })
      .catch(() => {
        if (!cancelled) setCompareBars([]);
      });
    return () => {
      cancelled = true;
    };
  }, [compareSymbol, symbol, count, timeframe]);

  const lastSnapshot = useMemo<HoverBar | null>(() => {
    if (bars.length < 2) return null;
    const b = bars[bars.length - 1];
    const prev = bars[bars.length - 2];
    const change = b.close - prev.close;
    const changePct = prev.close ? (change / prev.close) * 100 : 0;
    return {
      time: b.time,
      open: b.open,
      high: b.high,
      low: b.low,
      close: b.close,
      volume: b.volume,
      change,
      changePct,
      sma20: indicators.sma20 ? calcSma(bars, 20).slice(-1)[0]?.value : undefined,
      ema50: indicators.ema50 ? calcEma(bars, 50).slice(-1)[0]?.value : undefined,
      ema200: indicators.ema200 ? calcEma(bars, 200).slice(-1)[0]?.value : undefined,
      rsi: indicators.rsi ? calcRsi(bars, 14).slice(-1)[0]?.value : undefined,
      macd: indicators.macd ? calcMacd(bars).macd.slice(-1)[0]?.value : undefined,
    };
  }, [bars, indicators]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || bars.length === 0) return;

    const t0 = performance.now();
    const intraday =
      timeframe === "1m" ||
      timeframe === "5m" ||
      timeframe === "15m" ||
      timeframe === "1h" ||
      timeframe === "4h";
    const hasOsc = indicators.rsi || indicators.macd || indicators.sentiment;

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
        mode: magnet ? CrosshairMode.Magnet : CrosshairMode.Normal,
        vertLine: {
          color: "#787B86",
          width: 1,
          style: LineStyle.Dashed,
          labelBackgroundColor: "#2A2E39",
        },
        horzLine: {
          color: "#787B86",
          width: 1,
          style: LineStyle.Dashed,
          labelBackgroundColor: "#2A2E39",
        },
      },
      leftPriceScale: {
        visible: compareBars.length > 0,
        borderColor: "#2A2E39",
      },
      rightPriceScale: {
        borderColor: "#2A2E39",
        mode: logScale ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal,
        scaleMargins: hasOsc ? { top: 0.08, bottom: 0.28 } : { top: 0.08, bottom: 0.16 },
      },
      timeScale: {
        borderColor: "#2A2E39",
        timeVisible: intraday,
        secondsVisible: false,
      },
      width: el.clientWidth,
      height: el.clientHeight,
    });
    chartRef.current = chart;

    let mainSeries: ISeriesApi<"Candlestick"> | ISeriesApi<"Line"> | ISeriesApi<"Area">;
    if (chartStyle === "candles") {
      const candles = chart.addSeries(CandlestickSeries, {
        upColor: "#089981",
        downColor: "#F23645",
        borderVisible: false,
        wickUpColor: "#089981",
        wickDownColor: "#F23645",
      });
      candles.setData(
        bars.map((b) => ({
          time: b.time as UTCTimestamp,
          open: b.open,
          high: b.high,
          low: b.low,
          close: b.close,
        }))
      );
      mainSeries = candles;
    } else if (chartStyle === "line") {
      const line = chart.addSeries(LineSeries, { color: "#2962FF", lineWidth: 2 });
      line.setData(bars.map((b) => ({ time: b.time as UTCTimestamp, value: b.close })));
      mainSeries = line;
    } else {
      const area = chart.addSeries(AreaSeries, {
        lineColor: "#2962FF",
        topColor: "rgba(41, 98, 255, 0.18)",
        bottomColor: "rgba(19, 23, 34, 0)",
        lineWidth: 2,
      });
      area.setData(bars.map((b) => ({ time: b.time as UTCTimestamp, value: b.close })));
      mainSeries = area;
    }
    primarySeriesRef.current = mainSeries;

    const volume = chart.addSeries(HistogramSeries, {
      priceFormat: { type: "volume" },
      priceScaleId: "vol",
    });
    chart.priceScale("vol").applyOptions({
      scaleMargins: hasOsc ? { top: 0.72, bottom: 0.2 } : { top: 0.84, bottom: 0 },
      borderVisible: false,
    });
    volume.setData(
      bars.map((b) => ({
        time: b.time as UTCTimestamp,
        value: b.volume,
        color: b.close >= b.open ? "rgba(8, 153, 129, 0.30)" : "rgba(242, 54, 69, 0.30)",
      }))
    );

    const smaData = indicators.sma20 ? calcSma(bars, 20) : [];
    const ema50Data = indicators.ema50 ? calcEma(bars, 50) : [];
    const ema200Data = indicators.ema200 ? calcEma(bars, 200) : [];
    const rsiData = indicators.rsi ? calcRsi(bars, 14) : [];
    const macdObj = indicators.macd ? calcMacd(bars) : null;
    const compareData =
      compareSymbol && compareBars.length > 0 ? calcNormalizedCompare(bars, compareBars) : [];

    const smaMap = new Map(smaData.map((d) => [Number(d.time), d.value]));
    const ema50Map = new Map(ema50Data.map((d) => [Number(d.time), d.value]));
    const ema200Map = new Map(ema200Data.map((d) => [Number(d.time), d.value]));
    const rsiMap = new Map(rsiData.map((d) => [Number(d.time), d.value]));
    const macdMap = new Map((macdObj?.macd ?? []).map((d) => [Number(d.time), d.value]));
    const compareMap = new Map(compareData.map((d) => [Number(d.time), d.value]));
    const barByTime = new Map(bars.map((b, i) => [b.time, { b, prev: bars[Math.max(0, i - 1)] }]));

    if (smaData.length) {
      chart.addSeries(LineSeries, { color: "#2962FF", lineWidth: 1, priceLineVisible: false }).setData(smaData);
    }
    if (ema50Data.length) {
      chart.addSeries(LineSeries, { color: "#D97706", lineWidth: 1, priceLineVisible: false }).setData(ema50Data);
    }
    if (ema200Data.length) {
      chart.addSeries(LineSeries, { color: "#B2B5BE", lineWidth: 1, priceLineVisible: false }).setData(ema200Data);
    }
    if (indicators.bb && bars.length >= 20) {
      const bb = calcBollinger(bars, 20, 2);
      chart.addSeries(LineSeries, { color: "rgba(91, 124, 250, 0.65)", lineWidth: 1, priceLineVisible: false }).setData(bb.upper);
      chart.addSeries(LineSeries, { color: "rgba(91, 124, 250, 0.65)", lineWidth: 1, priceLineVisible: false }).setData(bb.lower);
    }
    if (indicators.vwap && bars.length >= 20) {
      chart.addSeries(LineSeries, { color: "#089981", lineWidth: 1, lineStyle: LineStyle.Dashed, priceLineVisible: false }).setData(calcRollingVwap(bars, 20));
    }
    if (compareData.length) {
      chart
        .addSeries(LineSeries, {
          color: "#EAB308",
          lineWidth: 1,
          priceScaleId: "left",
          priceFormat: { type: "custom", formatter: (v: number) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%` },
          priceLineVisible: false,
        })
        .setData(compareData);
    }

    if (indicators.rsi && rsiData.length) {
      const rsiSeries = chart.addSeries(LineSeries, {
        color: "#60A5FA",
        lineWidth: 1,
        priceScaleId: "osc",
        priceLineVisible: false,
      });
      chart.priceScale("osc").applyOptions({ scaleMargins: { top: 0.82, bottom: 0.02 }, borderVisible: false });
      rsiSeries.setData(rsiData);
      rsiSeries.createPriceLine({ price: 70, color: "rgba(242, 54, 69, 0.35)", lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: false });
      rsiSeries.createPriceLine({ price: 30, color: "rgba(8, 153, 129, 0.35)", lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: false });
    } else if (indicators.macd && macdObj && macdObj.hist.length) {
      chart.priceScale("osc").applyOptions({ scaleMargins: { top: 0.82, bottom: 0.02 }, borderVisible: false });
      chart.addSeries(HistogramSeries, { priceScaleId: "osc", priceLineVisible: false }).setData(macdObj.hist);
      chart.addSeries(LineSeries, { color: "#2962FF", lineWidth: 1, priceScaleId: "osc", priceLineVisible: false }).setData(macdObj.macd);
      chart.addSeries(LineSeries, { color: "#D97706", lineWidth: 1, priceScaleId: "osc", priceLineVisible: false }).setData(macdObj.signal);
    } else if (indicators.sentiment && bars.length >= 20) {
      chart.priceScale("osc").applyOptions({ scaleMargins: { top: 0.82, bottom: 0.02 }, borderVisible: false });
      chart.addSeries(HistogramSeries, { priceScaleId: "osc", priceLineVisible: false }).setData(
        bars.map((b, i) => {
          const val = Math.sin(i / 18) * 0.65;
          return {
            time: b.time as UTCTimestamp,
            value: val,
            color: val >= 0 ? "rgba(8, 153, 129, 0.55)" : "rgba(242, 54, 69, 0.55)",
          };
        })
      );
    }

    if (indicators.markers && bars.length > 40) {
      const entry = bars[Math.floor(bars.length * 0.35)];
      const exit = bars[Math.floor(bars.length * 0.7)];
      createSeriesMarkers(mainSeries, [
        { time: entry.time as UTCTimestamp, position: "belowBar", color: "#089981", shape: "arrowUp", text: "ENTRY (demo)" },
        { time: exit.time as UTCTimestamp, position: "aboveBar", color: "#F23645", shape: "arrowDown", text: "EXIT (demo)" },
      ]);
    }

    priceLinesRef.current.clear();
    for (const lvl of levels) {
      const pl = mainSeries.createPriceLine({
        price: lvl.price,
        color: "#2962FF",
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: "LVL",
      });
      priceLinesRef.current.set(lvl.id, pl);
    }

    chart.subscribeCrosshairMove((param) => {
      if (!param.time) {
        setHoverBar(null);
        return;
      }
      const ts = Number(param.time);
      const hit = barByTime.get(ts);
      if (!hit) {
        setHoverBar(null);
        return;
      }
      const ch = hit.b.close - hit.prev.close;
      const chPct = hit.prev.close ? (ch / hit.prev.close) * 100 : 0;
      setHoverBar({
        time: ts,
        open: hit.b.open,
        high: hit.b.high,
        low: hit.b.low,
        close: hit.b.close,
        volume: hit.b.volume,
        change: ch,
        changePct: chPct,
        sma20: smaMap.get(ts),
        ema50: ema50Map.get(ts),
        ema200: ema200Map.get(ts),
        rsi: rsiMap.get(ts),
        macd: macdMap.get(ts),
        comparePct: compareMap.get(ts),
      });
    });

    chart.subscribeClick((param) => {
      if (toolModeRef.current !== "hline" || !param.point) return;
      const price = mainSeries.coordinateToPrice(param.point.y);
      if (price === null || !Number.isFinite(price)) return;
      const rounded = Number(price.toFixed(price >= 10 ? 2 : 4));
      onAddLevelRef.current(rounded);
    });

    chart.timeScale().fitContent();
    onBarsLoadedRef.current?.(bars, Math.round(performance.now() - t0), demo);

    const ro = new ResizeObserver((entries) => {
      const rect = entries[0]?.contentRect;
      if (rect && rect.width > 0 && rect.height > 0) {
        chart.applyOptions({ width: Math.floor(rect.width), height: Math.floor(rect.height) });
      }
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
      chartRef.current = null;
      primarySeriesRef.current = null;
      chart.remove();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bars, compareBars, compareSymbol, chartStyle, indicators, logScale, magnet, timeframe, demo]);

  useEffect(() => {
    const series = primarySeriesRef.current;
    if (!series) return;
    const current = priceLinesRef.current;
    const keepIds = new Set(levels.map((l) => l.id));
    for (const [id, pl] of current.entries()) {
      if (!keepIds.has(id)) {
        series.removePriceLine(pl);
        current.delete(id);
      }
    }
    for (const lvl of levels) {
      if (!current.has(lvl.id)) {
        const pl = series.createPriceLine({
          price: lvl.price,
          color: "#2962FF",
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          axisLabelVisible: true,
          title: "LVL",
        });
        current.set(lvl.id, pl);
      }
    }
  }, [levels]);

  const activeBar = hoverBar ?? lastSnapshot;
  const intraday =
    timeframe === "1m" ||
    timeframe === "5m" ||
    timeframe === "15m" ||
    timeframe === "1h" ||
    timeframe === "4h";

  return (
    <div
      onMouseDown={onActivate}
      className={cn(
        "relative flex min-h-0 min-w-0 flex-1 flex-col bg-[#131722]",
        showActiveRing && active && "ring-1 ring-inset ring-[#2962FF]/70"
      )}
    >
      {error && (
        <div className="absolute left-3 top-14 z-30 rounded border border-[#F23645]/50 bg-[#1E222D] px-3 py-2 font-mono text-[11px] text-[#F23645]">
          {error}
        </div>
      )}

      {/* Floating OHLCV Legend */}
      <div className="pointer-events-none absolute left-3 top-2 z-10 flex max-w-[calc(100%-86px)] flex-col gap-0.5">
        <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
          <span className="font-mono text-[12px] font-semibold text-[#F0F3FA]">{symbol}</span>
          <span className="font-mono text-[10px] text-[#787B86]">· {timeframe}</span>
          <span
            className={cn(
              "rounded border px-1 py-px font-mono text-[9px] uppercase",
              demo
                ? "border-[#2A2E39] bg-[#161A25] text-[#B2B5BE]"
                : "border-[#089981]/50 bg-[#089981]/10 text-[#089981]"
            )}
          >
            {demo ? "DEMO" : `LIVE · ${feedSource.replace("_public", "").toUpperCase()}`}
          </span>
          {activeBar && (
            <div className="flex flex-wrap items-baseline gap-x-2 font-mono text-[10px] tabular-nums">
              <span className="text-[#787B86]">
                O <span className={activeBar.change >= 0 ? "text-[#089981]" : "text-[#F23645]"}>{fmtPrice(activeBar.open)}</span>
              </span>
              <span className="text-[#787B86]">
                H <span className={activeBar.change >= 0 ? "text-[#089981]" : "text-[#F23645]"}>{fmtPrice(activeBar.high)}</span>
              </span>
              <span className="text-[#787B86]">
                L <span className={activeBar.change >= 0 ? "text-[#089981]" : "text-[#F23645]"}>{fmtPrice(activeBar.low)}</span>
              </span>
              <span className="text-[#787B86]">
                C <span className={activeBar.change >= 0 ? "text-[#089981]" : "text-[#F23645]"}>{fmtPrice(activeBar.close)}</span>
              </span>
              <span className={activeBar.change >= 0 ? "text-[#089981]" : "text-[#F23645]"}>
                {activeBar.change >= 0 ? "+" : "−"}
                {fmtPrice(Math.abs(activeBar.change))} ({fmtSignedPct(activeBar.changePct)})
              </span>
              <span className="text-[#787B86]">
                Vol <span className="text-[#B2B5BE]">{fmtVolume(activeBar.volume)}</span>
              </span>
              {hoverBar && (
                <span className="text-[#787B86]">{formatAxisTime(hoverBar.time, intraday)}</span>
              )}
            </div>
          )}
        </div>

        <div className="pointer-events-auto flex flex-wrap items-center gap-x-2.5 gap-y-0.5 font-mono text-[10px] tabular-nums">
          {indicators.sma20 && (
            <button type="button" onClick={() => onToggleIndicator("sma20")} className="group flex items-center gap-1 text-[#B2B5BE] hover:text-[#F0F3FA]">
              <span className="text-[#2962FF]">SMA 20</span>
              {activeBar?.sma20 !== undefined && <span>{fmtPrice(activeBar.sma20)}</span>}
              <X className="h-2.5 w-2.5 opacity-0 group-hover:opacity-100" aria-hidden="true" />
            </button>
          )}
          {indicators.ema50 && (
            <button type="button" onClick={() => onToggleIndicator("ema50")} className="group flex items-center gap-1 text-[#B2B5BE] hover:text-[#F0F3FA]">
              <span className="text-[#D97706]">EMA 50</span>
              {activeBar?.ema50 !== undefined && <span>{fmtPrice(activeBar.ema50)}</span>}
              <X className="h-2.5 w-2.5 opacity-0 group-hover:opacity-100" aria-hidden="true" />
            </button>
          )}
          {indicators.ema200 && (
            <button type="button" onClick={() => onToggleIndicator("ema200")} className="group flex items-center gap-1 text-[#B2B5BE] hover:text-[#F0F3FA]">
              <span className="text-[#B2B5BE]">EMA 200</span>
              {activeBar?.ema200 !== undefined && <span>{fmtPrice(activeBar.ema200)}</span>}
              <X className="h-2.5 w-2.5 opacity-0 group-hover:opacity-100" aria-hidden="true" />
            </button>
          )}
          {indicators.bb && (
            <button type="button" onClick={() => onToggleIndicator("bb")} className="group flex items-center gap-1 text-[#B2B5BE] hover:text-[#F0F3FA]">
              <span className="text-[#5B7CFA]">BB(20,2)</span>
              <X className="h-2.5 w-2.5 opacity-0 group-hover:opacity-100" aria-hidden="true" />
            </button>
          )}
          {indicators.vwap && (
            <button type="button" onClick={() => onToggleIndicator("vwap")} className="group flex items-center gap-1 text-[#B2B5BE] hover:text-[#F0F3FA]">
              <span className="text-[#089981]">VWAP</span>
              <X className="h-2.5 w-2.5 opacity-0 group-hover:opacity-100" aria-hidden="true" />
            </button>
          )}
          {indicators.rsi && (
            <button type="button" onClick={() => onToggleIndicator("rsi")} className="group flex items-center gap-1 text-[#B2B5BE] hover:text-[#F0F3FA]">
              <span className="text-[#60A5FA]">RSI 14</span>
              {activeBar?.rsi !== undefined && <span>{activeBar.rsi.toFixed(1)}</span>}
              <X className="h-2.5 w-2.5 opacity-0 group-hover:opacity-100" aria-hidden="true" />
            </button>
          )}
          {indicators.macd && (
            <button type="button" onClick={() => onToggleIndicator("macd")} className="group flex items-center gap-1 text-[#B2B5BE] hover:text-[#F0F3FA]">
              <span className="text-[#2962FF]">MACD</span>
              {activeBar?.macd !== undefined && <span>{activeBar.macd.toFixed(2)}</span>}
              <X className="h-2.5 w-2.5 opacity-0 group-hover:opacity-100" aria-hidden="true" />
            </button>
          )}
          {indicators.sentiment && (
            <button type="button" onClick={() => onToggleIndicator("sentiment")} className="group flex items-center gap-1 text-[#B2B5BE] hover:text-[#F0F3FA]">
              <span className="text-[#089981]">Sentiment (demo)</span>
              <X className="h-2.5 w-2.5 opacity-0 group-hover:opacity-100" aria-hidden="true" />
            </button>
          )}
          {compareSymbol && (
            <button type="button" onClick={onClearCompare} className="group flex items-center gap-1 text-[#EAB308] hover:text-[#F0F3FA]">
              <span>vs {compareSymbol}</span>
              {activeBar?.comparePct !== undefined && <span>{fmtSignedPct(activeBar.comparePct)}</span>}
              <X className="h-2.5 w-2.5" aria-hidden="true" />
            </button>
          )}
        </div>
      </div>

      {toolMode === "hline" && active && (
        <div className="pointer-events-none absolute left-1/2 top-2 z-20 -translate-x-1/2 rounded border border-[#2962FF]/60 bg-[#1E222D] px-2.5 py-1 font-mono text-[10px] text-[#F0F3FA]">
          Click chart to place horizontal level · ESC to cancel
        </div>
      )}

      {loading && (
        <div className="pointer-events-none absolute inset-0 z-10 flex items-center justify-center bg-[#131722]/70 font-mono text-[11px] text-[#787B86]">
          Loading {symbol} {timeframe}…
        </div>
      )}

      <div
        ref={containerRef}
        className={cn("h-full w-full", toolMode === "hline" && "cursor-crosshair")}
      />
    </div>
  );
});
