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
import { ShapeLayer, type PlanLine } from "@/components/chart/shapes";
import { fetchBars, type BarItem, type Drawing, type Timeframe } from "@/lib/api";
import {
  calcBollinger,
  calcEma,
  calcMacd,
  calcNormalizedCompare,
  calcRollingVwap,
  calcRsi,
  calcSma,
} from "@/lib/indicators";
import { cn, compact as fmtVolume, price as fmtPrice, pctChange } from "@/lib/format";

const fmtSignedPct = (percent: number) => pctChange(percent / 100, 2);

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
}

export interface ChartFill {
  time: number;
  side: "buy" | "sell";
  label: string;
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
  fills: ChartFill[];
  active: boolean;
  showActiveRing: boolean;
  onActivate: () => void;
  onAddLevel: (price: number) => void;
  onToggleIndicator: (key: keyof IndicatorState) => void;
  onClearCompare: () => void;
  drawings?: Drawing[];
  plan?: PlanLine[];
  /** Newest price, painted onto the last bar. */
  livePrice?: number;
  /** Ask for newer bars this often. The view stays where it is. */
  refreshMs?: number;
  /** How many bars to show first. All of them when left out. */
  firstBars?: number;
  pickHint?: string;
}

const NO_DRAWINGS: Drawing[] = [];
const NO_PLAN: PlanLine[] = [];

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
  fills?: string[];
}

/** The chart draws on a canvas, which cannot read CSS variables, so the tokens are looked up once per chart. */
function tokens() {
  const css = getComputedStyle(document.documentElement);
  const read = (name: string) => css.getPropertyValue(name).trim();
  return {
    ground: read("--ground"),
    line: read("--line"),
    lineStrong: read("--line-strong"),
    ink: read("--ink"),
    soft: read("--soft"),
    muted: read("--muted"),
    up: read("--brand"),
    down: read("--down"),
    warn: read("--warn"),
    series1: read("--series-1"),
    series2: read("--series-2"),
  };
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
    fills,
    active,
    showActiveRing,
    onActivate,
    onAddLevel,
    onToggleIndicator,
    onClearCompare,
    drawings = NO_DRAWINGS,
    plan = NO_PLAN,
    livePrice,
    refreshMs = 0,
    firstBars,
    pickHint = "Click the chart to place a price line",
  },
  ref
) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const primarySeriesRef = useRef<
    ISeriesApi<"Candlestick"> | ISeriesApi<"Line"> | ISeriesApi<"Area"> | null
  >(null);
  const priceLinesRef = useRef<Map<string, IPriceLine>>(new Map());
  const layerRef = useRef<ShapeLayer | null>(null);
  const shapesRef = useRef({ drawings, plan });
  const viewRef = useRef<{ of: string; from: number; to: number; bars: number } | null>(null);
  const toolModeRef = useRef<ToolMode>(toolMode);
  const onAddLevelRef = useRef(onAddLevel);

  toolModeRef.current = toolMode;
  onAddLevelRef.current = onAddLevel;
  shapesRef.current = { drawings, plan };

  const [bars, setBars] = useState<BarItem[]>([]);
  const [compareBars, setCompareBars] = useState<BarItem[]>([]);
  const [hoverBar, setHoverBar] = useState<HoverBar | null>(null);
  const [loading, setLoading] = useState(true);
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
        chart.timeScale().setVisibleLogicalRange({ from: -0.03 * bars.length, to: bars.length + 2 });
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
    if (!refreshMs) return;
    let live = true;
    const timer = setInterval(() => {
      if (document.hidden) return;
      fetchBars(symbol, count, timeframe)
        .then((res) => {
          const next = res.bars[res.bars.length - 1];
          // A new bar redraws the chart. Changes inside the newest bar come through livePrice.
          if (live && next) setBars((old) => (old.length && old[old.length - 1].time === next.time ? old : res.bars));
        })
        .catch(() => {});
    }, refreshMs);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, [symbol, count, timeframe, refreshMs]);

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

    const intraday =
      timeframe === "1m" ||
      timeframe === "5m" ||
      timeframe === "15m" ||
      timeframe === "1h" ||
      timeframe === "4h";
    const hasOsc = indicators.rsi || indicators.macd;

    const c = tokens();
    const UP = c.up;
    const DOWN = c.down;
    const faded = (hex: string, alpha: string) => `${hex}${alpha}`;

    const chart = createChart(el, {
      layout: {
        background: { type: ColorType.Solid, color: c.ground },
        textColor: c.soft,
        fontFamily: "Archivo, system-ui, sans-serif",
        fontSize: 11,
      },
      grid: {
        vertLines: { visible: false },
        horzLines: { color: c.line },
      },
      crosshair: {
        mode: magnet ? CrosshairMode.Magnet : CrosshairMode.Normal,
        vertLine: {
          color: c.muted,
          width: 1,
          style: LineStyle.Dashed,
          labelBackgroundColor: c.lineStrong,
        },
        horzLine: {
          color: c.muted,
          width: 1,
          style: LineStyle.Dashed,
          labelBackgroundColor: c.lineStrong,
        },
      },
      leftPriceScale: {
        visible: compareBars.length > 0,
        borderColor: c.line,
      },
      rightPriceScale: {
        borderColor: c.line,
        mode: logScale ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal,
        scaleMargins: hasOsc ? { top: 0.08, bottom: 0.28 } : { top: 0.08, bottom: 0.16 },
      },
      timeScale: {
        borderColor: c.line,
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
        // Hollow means up, solid means down, so candles read without telling red from green.
        upColor: "transparent",
        downColor: DOWN,
        borderVisible: true,
        borderUpColor: UP,
        borderDownColor: DOWN,
        wickUpColor: UP,
        wickDownColor: DOWN,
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
      const line = chart.addSeries(LineSeries, { color: c.ink, lineWidth: 2 });
      line.setData(bars.map((b) => ({ time: b.time as UTCTimestamp, value: b.close })));
      mainSeries = line;
    } else {
      const area = chart.addSeries(AreaSeries, {
        lineColor: c.ink,
        topColor: faded(c.ink, "24"),
        bottomColor: faded(c.ink, "00"),
        lineWidth: 2,
      });
      area.setData(bars.map((b) => ({ time: b.time as UTCTimestamp, value: b.close })));
      mainSeries = area;
    }
    primarySeriesRef.current = mainSeries;
    const layer = new ShapeLayer(bars);
    mainSeries.attachPrimitive(layer);
    layer.show(shapesRef.current.drawings, shapesRef.current.plan);
    layerRef.current = layer;

    const volume = chart.addSeries(HistogramSeries, {
      priceFormat: { type: "volume" },
      priceScaleId: "vol",
      // The legend already gives the volume, and a tag here lands on the price labels.
      lastValueVisible: false,
      priceLineVisible: false,
    });
    chart.priceScale("vol").applyOptions({
      scaleMargins: hasOsc ? { top: 0.72, bottom: 0.2 } : { top: 0.84, bottom: 0 },
      borderVisible: false,
    });
    volume.setData(
      bars.map((b) => ({
        time: b.time as UTCTimestamp,
        value: b.volume,
        color: faded(b.close >= b.open ? UP : DOWN, "4d"),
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
      chart.addSeries(LineSeries, { color: c.series1, lineWidth: 1, priceLineVisible: false }).setData(smaData);
    }
    if (ema50Data.length) {
      chart.addSeries(LineSeries, { color: c.warn, lineWidth: 1, priceLineVisible: false }).setData(ema50Data);
    }
    if (ema200Data.length) {
      chart.addSeries(LineSeries, { color: c.soft, lineWidth: 1, priceLineVisible: false }).setData(ema200Data);
    }
    if (indicators.bb && bars.length >= 20) {
      const bb = calcBollinger(bars, 20, 2);
      chart.addSeries(LineSeries, { color: c.muted, lineWidth: 1, priceLineVisible: false }).setData(bb.upper);
      chart.addSeries(LineSeries, { color: c.muted, lineWidth: 1, priceLineVisible: false }).setData(bb.lower);
    }
    if (indicators.vwap && bars.length >= 20) {
      chart.addSeries(LineSeries, { color: c.series1, lineWidth: 1, lineStyle: LineStyle.Dashed, priceLineVisible: false }).setData(calcRollingVwap(bars, 20));
    }
    if (compareData.length) {
      chart
        .addSeries(LineSeries, {
          color: c.series2,
          lineWidth: 1,
          priceScaleId: "left",
          priceFormat: { type: "custom", formatter: (v: number) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%` },
          priceLineVisible: false,
        })
        .setData(compareData);
    }

    if (indicators.rsi && rsiData.length) {
      const rsiSeries = chart.addSeries(LineSeries, {
        color: c.series1,
        lineWidth: 1,
        priceScaleId: "osc",
        priceLineVisible: false,
      });
      chart.priceScale("osc").applyOptions({ scaleMargins: { top: 0.82, bottom: 0.02 }, borderVisible: false });
      rsiSeries.setData(rsiData);
      rsiSeries.createPriceLine({ price: 70, color: faded(DOWN, "59"), lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: false });
      rsiSeries.createPriceLine({ price: 30, color: faded(UP, "59"), lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: false });
    } else if (indicators.macd && macdObj && macdObj.hist.length) {
      chart.priceScale("osc").applyOptions({ scaleMargins: { top: 0.82, bottom: 0.02 }, borderVisible: false });
      chart.addSeries(HistogramSeries, { priceScaleId: "osc", priceLineVisible: false }).setData(macdObj.hist);
      chart.addSeries(LineSeries, { color: c.series1, lineWidth: 1, priceScaleId: "osc", priceLineVisible: false }).setData(macdObj.macd);
      chart.addSeries(LineSeries, { color: c.warn, lineWidth: 1, priceScaleId: "osc", priceLineVisible: false }).setData(macdObj.signal);
    }

    // Real fills only: every arrow is a trade one of the user's spaces actually made.
    const first = bars[0].time;
    const shown = fills.filter((f) => f.time >= first);
    const fillsAt = new Map<number, string[]>();
    if (shown.length) {
      createSeriesMarkers(
        mainSeries,
        shown.map((f) => {
          let at = first;
          for (const b of bars) {
            if (b.time > f.time) break;
            at = b.time;
          }
          fillsAt.set(at, [...(fillsAt.get(at) ?? []), `${f.side === "buy" ? "Bought" : "Sold"} by ${f.label}`]);
          return {
            time: at as UTCTimestamp,
            position: f.side === "buy" ? ("belowBar" as const) : ("aboveBar" as const),
            color: f.side === "buy" ? UP : DOWN,
            shape: f.side === "buy" ? ("arrowUp" as const) : ("arrowDown" as const),
          };
        }),
      );
    }

    priceLinesRef.current.clear();
    for (const lvl of levels) {
      const pl = mainSeries.createPriceLine({
        price: lvl.price,
        color: c.series1,
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: "",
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
        fills: fillsAt.get(ts),
      });
    });

    chart.subscribeClick((param) => {
      if (toolModeRef.current !== "hline" || !param.point) return;
      const price = mainSeries.coordinateToPrice(param.point.y);
      if (price === null || !Number.isFinite(price)) return;
      const rounded = Number(price.toFixed(price >= 10 ? 2 : 4));
      onAddLevelRef.current(rounded);
    });

    const of = `${symbol} ${timeframe}`;
    const view = viewRef.current;
    if (view?.of === of) {
      const added = Math.max(0, bars.length - view.bars);
      chart.timeScale().setVisibleLogicalRange({ from: view.from + added, to: view.to + added });
    } else if (firstBars && bars.length > firstBars) {
      chart.timeScale().setVisibleLogicalRange({ from: bars.length - firstBars, to: bars.length + firstBars * 0.12 });
    } else {
      // A little room before the first bar, or the first date on the axis is cut in half.
      chart.timeScale().setVisibleLogicalRange({ from: -0.03 * bars.length, to: bars.length + 2 });
    }

    const ro = new ResizeObserver((entries) => {
      const rect = entries[0]?.contentRect;
      if (rect && rect.width > 0 && rect.height > 0) {
        chart.applyOptions({ width: Math.floor(rect.width), height: Math.floor(rect.height) });
      }
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
      const seen = chart.timeScale().getVisibleLogicalRange();
      viewRef.current = seen ? { of, from: seen.from, to: seen.to, bars: bars.length } : null;
      layerRef.current = null;
      chartRef.current = null;
      primarySeriesRef.current = null;
      chart.remove();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bars, compareBars, compareSymbol, chartStyle, indicators, logScale, magnet, timeframe, fills]);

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
          color: tokens().series1,
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          axisLabelVisible: true,
          title: "",
        });
        current.set(lvl.id, pl);
      }
    }
  }, [levels]);

  useEffect(() => {
    layerRef.current?.show(drawings, plan);
  }, [drawings, plan]);

  useEffect(() => {
    const series = primarySeriesRef.current;
    const last = bars[bars.length - 1];
    if (!series || !last || !livePrice || Math.abs(livePrice / last.close - 1) > 0.5) return;
    const time = last.time as UTCTimestamp;
    if (chartStyle === "candles")
      (series as ISeriesApi<"Candlestick">).update({
        time,
        open: last.open,
        high: Math.max(last.high, livePrice),
        low: Math.min(last.low, livePrice),
        close: livePrice,
      });
    else (series as ISeriesApi<"Line">).update({ time, value: livePrice });
  }, [livePrice, bars, chartStyle, indicators]);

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
        "relative flex min-h-0 min-w-0 flex-1 flex-col bg-ground",
        showActiveRing && active && "ring-1 ring-inset ring-ink/70"
      )}
    >
      {error && (
        <div className="absolute left-3 top-14 z-30 rounded border border-down/50 bg-overlay px-3 py-2 text-body text-down">
          {error}
        </div>
      )}

      {/* Floating OHLCV Legend */}
      <div className="pointer-events-none absolute left-3 top-2 z-10 flex max-w-[calc(100%-86px)] flex-col gap-0.5">
        <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
          <span className="text-section font-semibold text-ink">{symbol}</span>
          <span className="text-meta text-muted">{timeframe}</span>
          {activeBar && (
            <div className="flex flex-wrap items-baseline gap-x-2 text-meta tabular-nums">
              <span className="text-muted">
                O <span className={activeBar.change >= 0 ? "text-up" : "text-down"}>{fmtPrice(activeBar.open)}</span>
              </span>
              <span className="text-muted">
                H <span className={activeBar.change >= 0 ? "text-up" : "text-down"}>{fmtPrice(activeBar.high)}</span>
              </span>
              <span className="text-muted">
                L <span className={activeBar.change >= 0 ? "text-up" : "text-down"}>{fmtPrice(activeBar.low)}</span>
              </span>
              <span className="text-muted">
                C <span className={activeBar.change >= 0 ? "text-up" : "text-down"}>{fmtPrice(activeBar.close)}</span>
              </span>
              <span className={activeBar.change >= 0 ? "text-up" : "text-down"}>
                {activeBar.change >= 0 ? "+" : "−"}
                {Math.abs(activeBar.change).toFixed(activeBar.close >= 1 ? 2 : 5)} ({fmtSignedPct(activeBar.changePct)})
              </span>
              <span className="text-muted">
                Vol <span className="text-soft">{fmtVolume(activeBar.volume)}</span>
              </span>
              {hoverBar && (
                <span className="text-muted">{formatAxisTime(hoverBar.time, intraday)}</span>
              )}
            </div>
          )}
        </div>

        <div className="pointer-events-auto flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-meta tabular-nums">
          {indicators.sma20 && (
            <button type="button" onClick={() => onToggleIndicator("sma20")} className="group flex items-center gap-1 text-soft hover:text-ink">
              <span className="text-series-1">SMA 20</span>
              {activeBar?.sma20 !== undefined && <span>{fmtPrice(activeBar.sma20)}</span>}
              <X className="h-2.5 w-2.5 opacity-0 group-hover:opacity-100" aria-hidden="true" />
            </button>
          )}
          {indicators.ema50 && (
            <button type="button" onClick={() => onToggleIndicator("ema50")} className="group flex items-center gap-1 text-soft hover:text-ink">
              <span className="text-warn">EMA 50</span>
              {activeBar?.ema50 !== undefined && <span>{fmtPrice(activeBar.ema50)}</span>}
              <X className="h-2.5 w-2.5 opacity-0 group-hover:opacity-100" aria-hidden="true" />
            </button>
          )}
          {indicators.ema200 && (
            <button type="button" onClick={() => onToggleIndicator("ema200")} className="group flex items-center gap-1 text-soft hover:text-ink">
              <span className="text-soft">EMA 200</span>
              {activeBar?.ema200 !== undefined && <span>{fmtPrice(activeBar.ema200)}</span>}
              <X className="h-2.5 w-2.5 opacity-0 group-hover:opacity-100" aria-hidden="true" />
            </button>
          )}
          {indicators.bb && (
            <button type="button" onClick={() => onToggleIndicator("bb")} className="group flex items-center gap-1 text-soft hover:text-ink">
              <span className="text-muted">BB(20,2)</span>
              <X className="h-2.5 w-2.5 opacity-0 group-hover:opacity-100" aria-hidden="true" />
            </button>
          )}
          {indicators.vwap && (
            <button type="button" onClick={() => onToggleIndicator("vwap")} className="group flex items-center gap-1 text-soft hover:text-ink">
              <span className="text-series-1">VWAP</span>
              <X className="h-2.5 w-2.5 opacity-0 group-hover:opacity-100" aria-hidden="true" />
            </button>
          )}
          {indicators.rsi && (
            <button type="button" onClick={() => onToggleIndicator("rsi")} className="group flex items-center gap-1 text-soft hover:text-ink">
              <span className="text-series-1">RSI 14</span>
              {activeBar?.rsi !== undefined && <span>{activeBar.rsi.toFixed(1)}</span>}
              <X className="h-2.5 w-2.5 opacity-0 group-hover:opacity-100" aria-hidden="true" />
            </button>
          )}
          {indicators.macd && (
            <button type="button" onClick={() => onToggleIndicator("macd")} className="group flex items-center gap-1 text-soft hover:text-ink">
              <span className="text-series-1">MACD</span>
              {activeBar?.macd !== undefined && <span>{activeBar.macd.toFixed(2)}</span>}
              <X className="h-2.5 w-2.5 opacity-0 group-hover:opacity-100" aria-hidden="true" />
            </button>
          )}
          {compareSymbol && (
            <button type="button" onClick={onClearCompare} className="group flex items-center gap-1 text-series-2 hover:text-ink">
              <span>vs {compareSymbol}</span>
              {activeBar?.comparePct !== undefined && <span>{fmtSignedPct(activeBar.comparePct)}</span>}
              <X className="h-2.5 w-2.5" aria-hidden="true" />
            </button>
          )}
        </div>
      </div>

      {/* Clear of the TradingView mark in the corner, which has to stay visible. */}
      {hoverBar?.fills && (
        <p className="pointer-events-none absolute bottom-8 left-14 z-10 rounded bg-overlay px-2 py-1 text-meta text-ink">{hoverBar.fills.join(". ")}</p>
      )}

      {toolMode === "hline" && active && (
        <div className="pointer-events-none absolute left-1/2 top-2 z-20 -translate-x-1/2 rounded border border-ink/60 bg-overlay px-2.5 py-1 text-meta text-ink">
          {pickHint}
        </div>
      )}

      {loading && (
        <div className="skeleton-in pointer-events-none absolute inset-0 z-10 flex items-end gap-1 bg-ground px-6 pt-16 pb-10" role="status">
          <span className="sr-only">
            Loading {symbol} {timeframe}
          </span>
          {Array.from({ length: 48 }, (_, i) => (
            <span key={i} aria-hidden className="flex-1 rounded-sm bg-raised" style={{ height: `${35 + 25 * Math.sin(i / 6) + (i % 5) * 4}%` }} />
          ))}
        </div>
      )}

      <div
        ref={containerRef}
        className={cn("h-full w-full", toolMode === "hline" && "cursor-crosshair")}
      />
    </div>
  );
});
