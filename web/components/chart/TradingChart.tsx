"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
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
import {
  Activity,
  ArrowUpDown,
  Bot,
  ChevronDown,
  ChevronUp,
  Crosshair,
  List,
  Magnet,
  Maximize2,
  Minus,
  Search,
  SlidersHorizontal,
  Trash2,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { Sparkline } from "@/components/Sparkline";
import {
  fetchAudit,
  fetchBars,
  fetchWatchlist,
  getWsUrl,
  launchBacktest,
  sendAiChat,
  type AuditEvent,
  type BacktestRun,
  type BarItem,
  type Timeframe,
  type WatchlistItem,
} from "@/lib/api";
import { cn, fmtPct, fmtPrice, fmtSignedPct, fmtTimestamp, fmtVolume } from "@/lib/format";

const TIMEFRAMES: Timeframe[] = ["1m", "5m", "15m", "1h", "4h", "1D", "1W"];
const RANGE_PRESETS: Array<{ label: string; bars: number | null }> = [
  { label: "1M", bars: 22 },
  { label: "3M", bars: 66 },
  { label: "6M", bars: 132 },
  { label: "1Y", bars: 252 },
  { label: "ALL", bars: null },
];

type ChartStyle = "candles" | "line" | "area";
type DockTab = "watchlist" | "ai" | "signals";
type BottomTab = "none" | "tester" | "audit" | "levels";
type ToolMode = "crosshair" | "hline";
type SortField = "symbol" | "last" | "change_pct" | "rvol";

interface IndicatorState {
  sma20: boolean;
  ema50: boolean;
  ema200: boolean;
  bb: boolean;
  vwap: boolean;
  rsi: boolean;
  sentiment: boolean;
  markers: boolean;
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
}

interface UserLevel {
  id: string;
  price: number;
}

function calcSma(bars: BarItem[], period: number): Array<{ time: UTCTimestamp; value: number }> {
  const out: Array<{ time: UTCTimestamp; value: number }> = [];
  let sum = 0;
  for (let i = 0; i < bars.length; i += 1) {
    sum += bars[i].close;
    if (i >= period) sum -= bars[i - period].close;
    if (i >= period - 1) out.push({ time: bars[i].time as UTCTimestamp, value: sum / period });
  }
  return out;
}

function calcEma(bars: BarItem[], period: number): Array<{ time: UTCTimestamp; value: number }> {
  if (bars.length < period) return [];
  const k = 2 / (period + 1);
  let ema = 0;
  for (let i = 0; i < period; i += 1) ema += bars[i].close;
  ema /= period;
  const out: Array<{ time: UTCTimestamp; value: number }> = [
    { time: bars[period - 1].time as UTCTimestamp, value: ema },
  ];
  for (let i = period; i < bars.length; i += 1) {
    ema = bars[i].close * k + ema * (1 - k);
    out.push({ time: bars[i].time as UTCTimestamp, value: ema });
  }
  return out;
}

function calcBollinger(bars: BarItem[], period = 20, mult = 2) {
  const upper: Array<{ time: UTCTimestamp; value: number }> = [];
  const lower: Array<{ time: UTCTimestamp; value: number }> = [];
  for (let i = period - 1; i < bars.length; i += 1) {
    let sum = 0;
    for (let j = i - period + 1; j <= i; j += 1) sum += bars[j].close;
    const mean = sum / period;
    let sq = 0;
    for (let j = i - period + 1; j <= i; j += 1) {
      const d = bars[j].close - mean;
      sq += d * d;
    }
    const sd = Math.sqrt(sq / period);
    const t = bars[i].time as UTCTimestamp;
    upper.push({ time: t, value: mean + mult * sd });
    lower.push({ time: t, value: mean - mult * sd });
  }
  return { upper, lower };
}

function calcRollingVwap(bars: BarItem[], window = 20) {
  const out: Array<{ time: UTCTimestamp; value: number }> = [];
  let pvSum = 0;
  let vSum = 0;
  for (let i = 0; i < bars.length; i += 1) {
    const tp = (bars[i].high + bars[i].low + bars[i].close) / 3;
    pvSum += tp * bars[i].volume;
    vSum += bars[i].volume;
    if (i >= window) {
      const oldTp =
        (bars[i - window].high + bars[i - window].low + bars[i - window].close) / 3;
      pvSum -= oldTp * bars[i - window].volume;
      vSum -= bars[i - window].volume;
    }
    if (vSum > 0) {
      out.push({ time: bars[i].time as UTCTimestamp, value: pvSum / vSum });
    }
  }
  return out;
}

function calcRsi(bars: BarItem[], period = 14): Array<{ time: UTCTimestamp; value: number }> {
  if (bars.length <= period) return [];
  let gains = 0;
  let losses = 0;
  for (let i = 1; i <= period; i += 1) {
    const diff = bars[i].close - bars[i - 1].close;
    if (diff > 0) gains += diff;
    else losses -= diff;
  }
  let avgGain = gains / period;
  let avgLoss = losses / period;
  const out: Array<{ time: UTCTimestamp; value: number }> = [];
  for (let i = period; i < bars.length; i += 1) {
    if (i > period) {
      const diff = bars[i].close - bars[i - 1].close;
      avgGain = (avgGain * (period - 1) + Math.max(diff, 0)) / period;
      avgLoss = (avgLoss * (period - 1) + Math.max(-diff, 0)) / period;
    }
    const rsi = avgLoss <= 1e-12 ? (avgGain > 0 ? 100 : 50) : 100 - 100 / (1 + avgGain / avgLoss);
    out.push({ time: bars[i].time as UTCTimestamp, value: rsi });
  }
  return out;
}

function formatAxisTime(ts: number, intraday: boolean): string {
  const iso = new Date(ts * 1000).toISOString();
  return intraday ? iso.slice(5, 16).replace("T", " ") : iso.slice(0, 10);
}

export function TradingChart() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const urlSymbol = searchParams.get("symbol");

  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const primarySeriesRef = useRef<ISeriesApi<"Candlestick"> | ISeriesApi<"Line"> | ISeriesApi<"Area"> | null>(null);
  const priceLineObjsRef = useRef<Map<string, IPriceLine>>(new Map());
  const toolModeRef = useRef<ToolMode>("crosshair");

  const [symbol, setSymbol] = useState((urlSymbol || "SPY").toUpperCase());
  const [timeframe, setTimeframe] = useState<Timeframe>("1D");
  const [count, setCount] = useState(500);
  const [chartStyle, setChartStyle] = useState<ChartStyle>("candles");
  const [logScale, setLogScale] = useState(false);
  const [magnet, setMagnet] = useState(false);
  const [toolMode, setToolMode] = useState<ToolMode>("crosshair");
  const [levels, setLevels] = useState<UserLevel[]>([]);
  const [indicators, setIndicators] = useState<IndicatorState>({
    sma20: true,
    ema50: true,
    ema200: false,
    bb: false,
    vwap: false,
    rsi: false,
    sentiment: false,
    markers: true,
  });

  const [indMenuOpen, setIndMenuOpen] = useState(false);
  const [symMenuOpen, setSymMenuOpen] = useState(false);
  const [symFilter, setSymFilter] = useState("");
  const [dockOpen, setDockOpen] = useState(true);
  const [dockTab, setDockTab] = useState<DockTab>("watchlist");
  const [bottomTab, setBottomTab] = useState<BottomTab>("none");

  const [bars, setBars] = useState<BarItem[]>([]);
  const [hoverBar, setHoverBar] = useState<HoverBar | null>(null);
  const [loadingBars, setLoadingBars] = useState(true);
  const [meta, setMeta] = useState<{ bars: number; renderMs: number; demo: boolean } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [wsStatus, setWsStatus] = useState<"connecting" | "live" | "offline">("connecting");

  // Watchlist state
  const [watchlist, setWatchlist] = useState<WatchlistItem[]>([]);
  const [wlFilter, setWlFilter] = useState("");
  const [wlAsset, setWlAsset] = useState<"ALL" | "ETF" | "Equity" | "Crypto">("ALL");
  const [sortField, setSortField] = useState<SortField>("symbol");
  const [sortAsc, setSortAsc] = useState(true);

  // AI Panel state
  const [aiQuestion, setAiQuestion] = useState("");
  const [aiMessages, setAiMessages] = useState<Array<{ role: string; text: string }>>([]);
  const [aiBusy, setAiBusy] = useState(false);

  // Bottom drawer state
  const [btStrategy, setBtStrategy] = useState("ts_momentum");
  const [btBusy, setBtBusy] = useState(false);
  const [btResult, setBtResult] = useState<BacktestRun | null>(null);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [utcClock, setUtcClock] = useState("");

  toolModeRef.current = toolMode;

  useEffect(() => {
    if (urlSymbol && urlSymbol.toUpperCase() !== symbol) {
      setSymbol(urlSymbol.toUpperCase());
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [urlSymbol]);

  const selectSymbol = useCallback(
    (next: string) => {
      const upper = next.toUpperCase();
      setSymbol(upper);
      setSymMenuOpen(false);
      setSymFilter("");
      setLevels([]);
      router.replace(`/chart?symbol=${encodeURIComponent(upper)}`, { scroll: false });
    },
    [router]
  );

  // UTC clock
  useEffect(() => {
    const tick = () => setUtcClock(new Date().toISOString().slice(11, 19) + " UTC");
    tick();
    const id = window.setInterval(tick, 1000);
    return () => window.clearInterval(id);
  }, []);

  // WebSocket status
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

  // Watchlist load
  useEffect(() => {
    fetchWatchlist()
      .then((res) => setWatchlist(res.items))
      .catch(() => {});
  }, []);

  // Audit load when bottom drawer opens to audit
  useEffect(() => {
    if (bottomTab !== "audit") return;
    fetchAudit("all")
      .then((res) => setAuditEvents(res.events.slice(0, 40)))
      .catch(() => {});
  }, [bottomTab]);

  // Escape key closes popovers / cancels drawing tool
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setIndMenuOpen(false);
        setSymMenuOpen(false);
        setToolMode("crosshair");
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  // Fetch OHLCV bars
  useEffect(() => {
    let cancelled = false;
    setLoadingBars(true);
    setError(null);
    fetchBars(symbol, count, timeframe)
      .then((res) => {
        if (cancelled) return;
        setBars(res.bars);
        setMeta({ bars: res.count, renderMs: 0, demo: res.demo });
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Failed to load bar series");
      })
      .finally(() => {
        if (!cancelled) setLoadingBars(false);
      });
    return () => {
      cancelled = true;
    };
  }, [symbol, count, timeframe]);

  // Derived signal telemetry from real bar series
  const telemetry = useMemo(() => {
    if (bars.length < 25) return null;
    const last = bars[bars.length - 1];
    const prev = bars[bars.length - 2];
    const change = last.close - prev.close;
    const changePct = prev.close ? (change / prev.close) * 100 : 0;
    const smaArr = calcSma(bars, 20);
    const emaArr = calcEma(bars, 50);
    const rsiArr = calcRsi(bars, 14);
    const sma20 = smaArr[smaArr.length - 1]?.value;
    const ema50 = emaArr[emaArr.length - 1]?.value;
    const rsi14 = rsiArr[rsiArr.length - 1]?.value ?? 50;

    // 20-bar annualized vol
    const rets: number[] = [];
    for (let i = Math.max(1, bars.length - 20); i < bars.length; i += 1) {
      if (bars[i - 1].close > 0) {
        rets.push(Math.log(bars[i].close / bars[i - 1].close));
      }
    }
    const meanR = rets.reduce((a, b) => a + b, 0) / (rets.length || 1);
    const varR =
      rets.reduce((a, b) => a + (b - meanR) * (b - meanR), 0) / Math.max(1, rets.length - 1);
    const annVol = Math.sqrt(varR) * Math.sqrt(252);

    const bb = calcBollinger(bars, 20, 2);
    const upper = bb.upper[bb.upper.length - 1]?.value ?? last.close;
    const lower = bb.lower[bb.lower.length - 1]?.value ?? last.close;
    const bbPos = upper > lower ? ((last.close - lower) / (upper - lower)) * 100 : 50;

    const avgVol =
      bars.slice(-21, -1).reduce((a, b) => a + b.volume, 0) / Math.min(20, bars.length - 1);
    const rvol = avgVol > 0 ? last.volume / avgVol : 1;

    return {
      last,
      change,
      changePct,
      sma20,
      ema50,
      rsi14,
      annVol,
      bbPos,
      rvol,
    };
  }, [bars]);

  // Mount & rebuild chart when series/settings change
  useEffect(() => {
    const el = containerRef.current;
    if (!el || bars.length === 0) return;

    const t0 = performance.now();
    const intraday = timeframe === "1m" || timeframe === "5m" || timeframe === "15m" || timeframe === "1h" || timeframe === "4h";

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
      rightPriceScale: {
        borderColor: "#2A2E39",
        mode: logScale ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal,
        scaleMargins:
          indicators.rsi || indicators.sentiment
            ? { top: 0.08, bottom: 0.28 }
            : { top: 0.08, bottom: 0.16 },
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
      const line = chart.addSeries(LineSeries, {
        color: "#2962FF",
        lineWidth: 2,
      });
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

    // Volume histogram tucked at base
    const volume = chart.addSeries(HistogramSeries, {
      priceFormat: { type: "volume" },
      priceScaleId: "vol",
    });
    chart.priceScale("vol").applyOptions({
      scaleMargins: indicators.rsi || indicators.sentiment ? { top: 0.72, bottom: 0.2 } : { top: 0.84, bottom: 0 },
      borderVisible: false,
    });
    volume.setData(
      bars.map((b) => ({
        time: b.time as UTCTimestamp,
        value: b.volume,
        color: b.close >= b.open ? "rgba(8, 153, 129, 0.32)" : "rgba(242, 54, 69, 0.32)",
      }))
    );

    // Optional overlays
    const smaData = indicators.sma20 ? calcSma(bars, 20) : [];
    const ema50Data = indicators.ema50 ? calcEma(bars, 50) : [];
    const ema200Data = indicators.ema200 ? calcEma(bars, 200) : [];
    const rsiData = indicators.rsi ? calcRsi(bars, 14) : [];

    const smaMap = new Map(smaData.map((d) => [Number(d.time), d.value]));
    const ema50Map = new Map(ema50Data.map((d) => [Number(d.time), d.value]));
    const ema200Map = new Map(ema200Data.map((d) => [Number(d.time), d.value]));
    const rsiMap = new Map(rsiData.map((d) => [Number(d.time), d.value]));
    const barByTime = new Map(bars.map((b, i) => [b.time, { b, prev: bars[Math.max(0, i - 1)] }]));

    if (indicators.sma20 && smaData.length) {
      chart
        .addSeries(LineSeries, { color: "#2962FF", lineWidth: 1, priceLineVisible: false })
        .setData(smaData);
    }
    if (indicators.ema50 && ema50Data.length) {
      chart
        .addSeries(LineSeries, { color: "#D97706", lineWidth: 1, priceLineVisible: false })
        .setData(ema50Data);
    }
    if (indicators.ema200 && ema200Data.length) {
      chart
        .addSeries(LineSeries, { color: "#B2B5BE", lineWidth: 1, priceLineVisible: false })
        .setData(ema200Data);
    }
    if (indicators.bb && bars.length >= 20) {
      const bb = calcBollinger(bars, 20, 2);
      chart
        .addSeries(LineSeries, {
          color: "rgba(91, 124, 250, 0.65)",
          lineWidth: 1,
          priceLineVisible: false,
        })
        .setData(bb.upper);
      chart
        .addSeries(LineSeries, {
          color: "rgba(91, 124, 250, 0.65)",
          lineWidth: 1,
          priceLineVisible: false,
        })
        .setData(bb.lower);
    }
    if (indicators.vwap && bars.length >= 20) {
      chart
        .addSeries(LineSeries, {
          color: "#089981",
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          priceLineVisible: false,
        })
        .setData(calcRollingVwap(bars, 20));
    }

    if (indicators.rsi && rsiData.length) {
      const rsiSeries = chart.addSeries(LineSeries, {
        color: "#60A5FA",
        lineWidth: 1,
        priceScaleId: "rsi",
        priceLineVisible: false,
      });
      chart.priceScale("rsi").applyOptions({
        scaleMargins: { top: 0.82, bottom: 0.02 },
        borderVisible: false,
      });
      rsiSeries.setData(rsiData);
      rsiSeries.createPriceLine({
        price: 70,
        color: "rgba(242, 54, 69, 0.35)",
        lineWidth: 1,
        lineStyle: LineStyle.Dotted,
        axisLabelVisible: false,
      });
      rsiSeries.createPriceLine({
        price: 30,
        color: "rgba(8, 153, 129, 0.35)",
        lineWidth: 1,
        lineStyle: LineStyle.Dotted,
        axisLabelVisible: false,
      });
    } else if (indicators.sentiment && bars.length >= 20) {
      const sent = chart.addSeries(HistogramSeries, {
        priceScaleId: "sent",
        priceLineVisible: false,
      });
      chart.priceScale("sent").applyOptions({
        scaleMargins: { top: 0.82, bottom: 0.02 },
        borderVisible: false,
      });
      sent.setData(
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
        {
          time: entry.time as UTCTimestamp,
          position: "belowBar",
          color: "#089981",
          shape: "arrowUp",
          text: "ENTRY (demo)",
        },
        {
          time: exit.time as UTCTimestamp,
          position: "aboveBar",
          color: "#F23645",
          shape: "arrowDown",
          text: "EXIT (demo)",
        },
      ]);
    }

    // Re-apply user-drawn horizontal price lines
    priceLineObjsRef.current.clear();
    for (const lvl of levels) {
      const pl = mainSeries.createPriceLine({
        price: lvl.price,
        color: "#2962FF",
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: "LVL",
      });
      priceLineObjsRef.current.set(lvl.id, pl);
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
      });
    });

    chart.subscribeClick((param) => {
      if (toolModeRef.current !== "hline" || !param.point) return;
      const price = mainSeries.coordinateToPrice(param.point.y);
      if (price === null || !Number.isFinite(price)) return;
      const rounded = Number(price.toFixed(price >= 10 ? 2 : 4));
      setLevels((prev) => [...prev, { id: `lvl-${Date.now()}-${prev.length}`, price: rounded }]);
      setToolMode("crosshair");
    });

    chart.timeScale().fitContent();
    setMeta((prev) => ({
      bars: bars.length,
      renderMs: Math.round(performance.now() - t0),
      demo: prev?.demo ?? true,
    }));

    const ro = new ResizeObserver((entries) => {
      const rect = entries[0]?.contentRect;
      if (rect && rect.width > 0 && rect.height > 0) {
        chart.applyOptions({
          width: Math.floor(rect.width),
          height: Math.floor(rect.height),
        });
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
  }, [bars, chartStyle, indicators, logScale, magnet, timeframe]);

  // Keep user-drawn horizontal lines synced without rebuilding the entire chart
  useEffect(() => {
    const series = primarySeriesRef.current;
    if (!series) return;
    const current = priceLineObjsRef.current;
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

  function applyRange(numBars: number | null) {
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
  }

  function zoom(factor: number) {
    const chart = chartRef.current;
    if (!chart) return;
    const range = chart.timeScale().getVisibleLogicalRange();
    if (!range) return;
    const center = (range.from + range.to) / 2;
    const half = ((range.to - range.from) / 2) * factor;
    chart.timeScale().setVisibleLogicalRange({ from: center - half, to: center + half });
  }

  async function handleQuickBacktest() {
    setBtBusy(true);
    try {
      const res = await launchBacktest(btStrategy, symbol, 360);
      setBtResult(res);
    } finally {
      setBtBusy(false);
    }
  }

  async function handleAskAi(e: React.FormEvent) {
    e.preventDefault();
    const q = aiQuestion.trim();
    if (!q) return;
    setAiQuestion("");
    setAiMessages((prev) => [...prev, { role: "user", text: q }]);
    setAiBusy(true);
    try {
      const res = await sendAiChat(`[${symbol} ${timeframe}] ${q}`);
      setAiMessages((prev) => [...prev, { role: "assistant", text: res.reply }]);
    } catch (err: unknown) {
      setAiMessages((prev) => [
        ...prev,
        { role: "assistant", text: err instanceof Error ? err.message : "Request failed" },
      ]);
    } finally {
      setAiBusy(false);
    }
  }

  const filteredWatchlist = useMemo(() => {
    const q = wlFilter.trim().toLowerCase();
    const items = watchlist.filter((item) => {
      if (wlAsset !== "ALL" && item.asset_class !== wlAsset) return false;
      if (!q) return true;
      return item.symbol.toLowerCase().includes(q) || item.name.toLowerCase().includes(q);
    });
    const dir = sortAsc ? 1 : -1;
    return [...items].sort((a, b) => {
      if (sortField === "symbol") return a.symbol.localeCompare(b.symbol) * dir;
      return (a[sortField] - b[sortField]) * dir;
    });
  }, [watchlist, wlFilter, wlAsset, sortField, sortAsc]);

  function toggleSort(field: SortField) {
    if (sortField === field) setSortAsc((p) => !p);
    else {
      setSortField(field);
      setSortAsc(field === "symbol");
    }
  }

  const activeBar = hoverBar ?? (telemetry ? {
    time: telemetry.last.time,
    open: telemetry.last.open,
    high: telemetry.last.high,
    low: telemetry.last.low,
    close: telemetry.last.close,
    volume: telemetry.last.volume,
    change: telemetry.change,
    changePct: telemetry.changePct,
    sma20: telemetry.sma20,
    ema50: telemetry.ema50,
    ema200: undefined,
    rsi: telemetry.rsi14,
  } : null);

  const activeIndCount = Object.values(indicators).filter(Boolean).length;
  const intraday = timeframe === "1m" || timeframe === "5m" || timeframe === "15m" || timeframe === "1h" || timeframe === "4h";
  const symMatches = watchlist.filter((s) => {
    const q = symFilter.trim().toLowerCase();
    return !q || s.symbol.toLowerCase().includes(q) || s.name.toLowerCase().includes(q);
  });

  return (
    <div className="flex h-full w-full flex-col overflow-hidden bg-[#131722]">
      <h1 className="sr-only">Chart Terminal — {symbol}</h1>

      {/* 38px TradingView-grade Chart Header Toolbar */}
      <div className="relative z-20 flex h-[38px] shrink-0 items-center justify-between gap-2 border-b border-[#2A2E39] bg-[#131722] px-2">
        <div className="flex min-w-0 items-center gap-1">
          {/* Symbol Dropdown Button */}
          <div className="relative">
            <button
              type="button"
              onClick={() => {
                setSymMenuOpen((p) => !p);
                setIndMenuOpen(false);
              }}
              className="hx-btn flex h-7 items-center gap-1.5 rounded px-2 text-[12px] font-semibold text-[#F0F3FA] hover:bg-[#1E222D]"
            >
              <Search className="h-3.5 w-3.5 text-[#787B86]" strokeWidth={1.6} aria-hidden="true" />
              <span className="font-mono tracking-tight">{symbol}</span>
              <ChevronDown className="h-3 w-3 text-[#787B86]" strokeWidth={1.75} aria-hidden="true" />
            </button>

            {symMenuOpen && (
              <div className="absolute left-0 top-8 z-40 w-72 overflow-hidden rounded-md border border-[#363A45] bg-[#1E222D]">
                <div className="border-b border-[#2A2E39] p-2">
                  <input
                    autoFocus
                    type="text"
                    value={symFilter}
                    onChange={(e) => setSymFilter(e.target.value)}
                    placeholder="Filter symbol…"
                    className="w-full rounded border border-[#363A45] bg-[#131722] px-2.5 py-1 font-mono text-[12px] text-[#F0F3FA] placeholder-[#787B86] focus:border-[#2962FF] focus:outline-none"
                  />
                </div>
                <div className="max-h-64 overflow-y-auto py-1">
                  {symMatches.map((item) => (
                    <button
                      key={item.symbol}
                      type="button"
                      onClick={() => selectSymbol(item.symbol)}
                      className={cn(
                        "hx-row flex w-full items-center justify-between px-3 py-1.5 text-left text-[12px]",
                        item.symbol === symbol
                          ? "bg-[#2A2E39] text-[#F0F3FA]"
                          : "text-[#D1D4DC] hover:bg-[#2A2E39]/70"
                      )}
                    >
                      <span className="min-w-0">
                        <span className="block font-mono font-semibold">{item.symbol}</span>
                        <span className="block truncate text-[10px] text-[#787B86]">
                          {item.name}
                        </span>
                      </span>
                      <span className="shrink-0 text-right font-mono text-[11px] tabular-nums">
                        <span className="block text-[#D1D4DC]">{fmtPrice(item.last)}</span>
                        <span
                          className={
                            item.change_pct >= 0 ? "text-[#089981]" : "text-[#F23645]"
                          }
                        >
                          {fmtSignedPct(item.change_pct)}
                        </span>
                      </span>
                    </button>
                  ))}
                  {symFilter.trim() &&
                    !symMatches.some(
                      (s) => s.symbol.toUpperCase() === symFilter.trim().toUpperCase()
                    ) && (
                      <button
                        type="button"
                        onClick={() => selectSymbol(symFilter.trim().toUpperCase())}
                        className="hx-row w-full border-t border-[#2A2E39] px-3 py-2 text-left font-mono text-[11px] text-[#2962FF] hover:bg-[#2A2E39]"
                      >
                        Load custom symbol: {symFilter.trim().toUpperCase()}
                      </button>
                    )}
                </div>
              </div>
            )}
          </div>

          <span className="mx-1 h-4 w-px bg-[#2A2E39]" aria-hidden="true" />

          {/* Timeframe Selector */}
          <div className="flex items-center gap-0.5" role="group" aria-label="Timeframe">
            {TIMEFRAMES.map((tf) => (
              <button
                key={tf}
                type="button"
                onClick={() => setTimeframe(tf)}
                className={cn(
                  "hx-btn h-7 rounded px-2 font-mono text-[11px] font-medium whitespace-nowrap",
                  timeframe === tf
                    ? "bg-[#2962FF]/15 text-[#2962FF]"
                    : "text-[#B2B5BE] hover:bg-[#1E222D] hover:text-[#F0F3FA]"
                )}
              >
                {tf}
              </button>
            ))}
          </div>

          <span className="mx-1 hidden h-4 w-px bg-[#2A2E39] sm:inline-block" aria-hidden="true" />

          {/* Chart Style */}
          <div className="hidden items-center gap-0.5 sm:flex" role="group" aria-label="Chart style">
            {(["candles", "line", "area"] as ChartStyle[]).map((style) => (
              <button
                key={style}
                type="button"
                onClick={() => setChartStyle(style)}
                className={cn(
                  "hx-btn h-7 rounded px-2 text-[11px] capitalize",
                  chartStyle === style
                    ? "bg-[#1E222D] text-[#F0F3FA]"
                    : "text-[#787B86] hover:bg-[#1E222D] hover:text-[#D1D4DC]"
                )}
              >
                {style}
              </button>
            ))}
          </div>

          <span className="mx-1 h-4 w-px bg-[#2A2E39]" aria-hidden="true" />

          {/* Indicators Popover */}
          <div className="relative">
            <button
              type="button"
              onClick={() => {
                setIndMenuOpen((p) => !p);
                setSymMenuOpen(false);
              }}
              className="hx-btn flex h-7 items-center gap-1.5 rounded px-2 text-[11px] font-medium text-[#D1D4DC] hover:bg-[#1E222D] whitespace-nowrap"
            >
              <SlidersHorizontal
                className="h-3.5 w-3.5 text-[#787B86]"
                strokeWidth={1.6}
                aria-hidden="true"
              />
              <span>Indicators</span>
              <span className="rounded bg-[#1E222D] px-1 font-mono text-[10px] tabular-nums text-[#B2B5BE]">
                {activeIndCount}
              </span>
            </button>

            {indMenuOpen && (
              <div className="absolute left-0 top-8 z-40 w-56 rounded-md border border-[#363A45] bg-[#1E222D] p-1.5">
                {(
                  [
                    ["sma20", "SMA 20", "#2962FF"],
                    ["ema50", "EMA 50", "#D97706"],
                    ["ema200", "EMA 200", "#B2B5BE"],
                    ["bb", "Bollinger Bands (20, 2)", "#5B7CFA"],
                    ["vwap", "Rolling VWAP (20)", "#089981"],
                    ["rsi", "RSI (14) Oscillator", "#60A5FA"],
                    ["sentiment", "AI Sentiment (demo)", "#089981"],
                    ["markers", "Trade Markers (demo)", "#D1D4DC"],
                  ] as Array<[keyof IndicatorState, string, string]>
                ).map(([key, label, swatch]) => (
                  <label
                    key={key}
                    className="hx-row flex cursor-pointer items-center justify-between rounded px-2 py-1.5 text-[12px] text-[#D1D4DC] hover:bg-[#2A2E39]"
                  >
                    <span className="flex items-center gap-2">
                      <span
                        className="h-2 w-2 rounded-full"
                        style={{ backgroundColor: swatch }}
                        aria-hidden="true"
                      />
                      <span>{label}</span>
                    </span>
                    <input
                      type="checkbox"
                      checked={indicators[key]}
                      onChange={(e) =>
                        setIndicators((prev) => {
                          const next = { ...prev, [key]: e.target.checked };
                          // RSI and Sentiment share the lower oscillator pane cleanly
                          if (key === "rsi" && e.target.checked) next.sentiment = false;
                          if (key === "sentiment" && e.target.checked) next.rsi = false;
                          return next;
                        })
                      }
                      className="h-3.5 w-3.5 rounded accent-[#2962FF]"
                    />
                  </label>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Right Toolbar Controls */}
        <div className="flex shrink-0 items-center gap-1.5">
          <select
            value={count}
            onChange={(e) => setCount(Number(e.target.value))}
            aria-label="Bar count"
            className="h-7 rounded border border-[#2A2E39] bg-[#161A25] px-1.5 font-mono text-[10px] text-[#B2B5BE] focus:border-[#2962FF] focus:outline-none"
          >
            <option value={500}>500 bars</option>
            <option value={5000}>5k bars</option>
            <option value={100000}>100k bars</option>
          </select>

          <button
            type="button"
            onClick={() => setLogScale((p) => !p)}
            title="Toggle logarithmic price scale"
            className={cn(
              "hx-btn hidden h-7 rounded px-2 font-mono text-[10px] font-medium md:inline-flex md:items-center",
              logScale
                ? "bg-[#2962FF]/15 text-[#2962FF]"
                : "text-[#787B86] hover:bg-[#1E222D] hover:text-[#D1D4DC]"
            )}
          >
            LOG
          </button>

          <div
            className="hidden items-center gap-1.5 rounded px-1.5 font-mono text-[10px] lg:flex"
            title="WebSocket live feed status"
          >
            <span
              className={cn(
                "h-1.5 w-1.5 rounded-full",
                wsStatus === "live"
                  ? "bg-[#089981]"
                  : wsStatus === "connecting"
                    ? "bg-[#D97706]"
                    : "bg-[#787B86]"
              )}
              aria-hidden="true"
            />
            <span className="text-[#B2B5BE]">
              {wsStatus.toUpperCase()}
              {meta ? ` · ${meta.renderMs}ms` : ""}
            </span>
          </div>

          <span className="mx-0.5 h-4 w-px bg-[#2A2E39]" aria-hidden="true" />

          {/* Right Panel Switcher */}
          {(
            [
              { id: "watchlist", icon: List, label: "Watchlist" },
              { id: "ai", icon: Bot, label: "AI Analyst" },
              { id: "signals", icon: Activity, label: "Signals" },
            ] as Array<{ id: DockTab; icon: typeof List; label: string }>
          ).map((btn) => {
            const Icon = btn.icon;
            const active = dockOpen && dockTab === btn.id;
            return (
              <button
                key={btn.id}
                type="button"
                aria-label={btn.label}
                title={btn.label}
                onClick={() => {
                  if (dockOpen && dockTab === btn.id) setDockOpen(false);
                  else {
                    setDockTab(btn.id);
                    setDockOpen(true);
                  }
                }}
                className={cn(
                  "hx-btn flex h-7 w-7 items-center justify-center rounded",
                  active
                    ? "bg-[#2962FF]/15 text-[#2962FF]"
                    : "text-[#787B86] hover:bg-[#1E222D] hover:text-[#D1D4DC]"
                )}
              >
                <Icon className="h-3.5 w-3.5" strokeWidth={1.6} aria-hidden="true" />
              </button>
            );
          })}
        </div>
      </div>

      {/* Main Split Terminal Area */}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        {/* 42px Left Drawing/Tool Rail */}
        <div className="flex w-[42px] shrink-0 flex-col items-center gap-1 border-r border-[#2A2E39] bg-[#131722] py-2">
          <button
            type="button"
            title="Crosshair cursor"
            aria-label="Crosshair cursor"
            onClick={() => setToolMode("crosshair")}
            className={cn(
              "hx-btn flex h-8 w-8 items-center justify-center rounded",
              toolMode === "crosshair"
                ? "bg-[#2962FF]/15 text-[#2962FF]"
                : "text-[#787B86] hover:bg-[#1E222D] hover:text-[#D1D4DC]"
            )}
          >
            <Crosshair className="h-4 w-4" strokeWidth={1.6} aria-hidden="true" />
          </button>

          <button
            type="button"
            title="Horizontal price level (click chart to place)"
            aria-label="Horizontal price level tool"
            onClick={() => setToolMode((m) => (m === "hline" ? "crosshair" : "hline"))}
            className={cn(
              "hx-btn flex h-8 w-8 items-center justify-center rounded",
              toolMode === "hline"
                ? "bg-[#2962FF] text-white"
                : "text-[#787B86] hover:bg-[#1E222D] hover:text-[#D1D4DC]"
            )}
          >
            <Minus className="h-4 w-4" strokeWidth={1.8} aria-hidden="true" />
          </button>

          <button
            type="button"
            title="Magnet mode (snap to OHLC)"
            aria-label="Toggle magnet mode"
            onClick={() => setMagnet((m) => !m)}
            className={cn(
              "hx-btn flex h-8 w-8 items-center justify-center rounded",
              magnet
                ? "bg-[#2962FF]/15 text-[#2962FF]"
                : "text-[#787B86] hover:bg-[#1E222D] hover:text-[#D1D4DC]"
            )}
          >
            <Magnet className="h-4 w-4" strokeWidth={1.6} aria-hidden="true" />
          </button>

          <span className="my-1 h-px w-5 bg-[#2A2E39]" aria-hidden="true" />

          <button
            type="button"
            title="Zoom in"
            aria-label="Zoom in"
            onClick={() => zoom(0.7)}
            className="hx-btn flex h-8 w-8 items-center justify-center rounded text-[#787B86] hover:bg-[#1E222D] hover:text-[#D1D4DC]"
          >
            <ZoomIn className="h-4 w-4" strokeWidth={1.6} aria-hidden="true" />
          </button>

          <button
            type="button"
            title="Zoom out"
            aria-label="Zoom out"
            onClick={() => zoom(1.4)}
            className="hx-btn flex h-8 w-8 items-center justify-center rounded text-[#787B86] hover:bg-[#1E222D] hover:text-[#D1D4DC]"
          >
            <ZoomOut className="h-4 w-4" strokeWidth={1.6} aria-hidden="true" />
          </button>

          <button
            type="button"
            title="Fit all bars"
            aria-label="Fit all bars"
            onClick={() => applyRange(null)}
            className="hx-btn flex h-8 w-8 items-center justify-center rounded text-[#787B86] hover:bg-[#1E222D] hover:text-[#D1D4DC]"
          >
            <Maximize2 className="h-3.5 w-3.5" strokeWidth={1.6} aria-hidden="true" />
          </button>

          {levels.length > 0 && (
            <>
              <span className="my-1 h-px w-5 bg-[#2A2E39]" aria-hidden="true" />
              <button
                type="button"
                title={`Clear ${levels.length} horizontal level(s)`}
                aria-label="Clear drawn price levels"
                onClick={() => setLevels([])}
                className="hx-btn relative flex h-8 w-8 items-center justify-center rounded text-[#787B86] hover:bg-[#1E222D] hover:text-[#F23645]"
              >
                <Trash2 className="h-3.5 w-3.5" strokeWidth={1.6} aria-hidden="true" />
                <span className="absolute right-0.5 top-0.5 rounded bg-[#2962FF] px-1 font-mono text-[8px] font-semibold leading-tight text-white">
                  {levels.length}
                </span>
              </button>
            </>
          )}
        </div>

        {/* Center Chart Canvas + Bottom Drawer */}
        <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
          <div className="relative min-h-0 flex-1 bg-[#131722]">
            {error && (
              <div className="absolute left-3 top-14 z-30 rounded border border-[#F23645]/50 bg-[#1E222D] px-3 py-2 font-mono text-[11px] text-[#F23645]">
                {error}
              </div>
            )}

            {/* Floating TradingView OHLCV Legend Overlay */}
            <div className="pointer-events-none absolute left-3 top-2 z-10 flex max-w-[calc(100%-88px)] flex-col gap-1">
              <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-0.5">
                <span className="font-mono text-[13px] font-semibold text-[#F0F3FA]">
                  {symbol}
                </span>
                <span className="font-mono text-[11px] text-[#787B86]">· {timeframe}</span>
                {meta?.demo && (
                  <span className="rounded border border-[#2A2E39] bg-[#161A25] px-1 py-px font-mono text-[9px] font-medium tracking-wider text-[#B2B5BE]">
                    DEMO
                  </span>
                )}
                {activeBar && (
                  <div className="flex flex-wrap items-baseline gap-x-2 font-mono text-[11px] tabular-nums">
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
                      <span className="text-[#787B86]">
                        {formatAxisTime(hoverBar.time, intraday)}
                      </span>
                    )}
                  </div>
                )}
              </div>

              {/* Active indicator legend chips */}
              <div className="pointer-events-auto flex flex-wrap items-center gap-x-3 gap-y-0.5 font-mono text-[10px] tabular-nums">
                {indicators.sma20 && (
                  <button
                    type="button"
                    onClick={() => setIndicators((p) => ({ ...p, sma20: false }))}
                    className="group flex items-center gap-1 text-[#B2B5BE] hover:text-[#F0F3FA]"
                  >
                    <span className="text-[#2962FF]">SMA 20</span>
                    {activeBar?.sma20 !== undefined && (
                      <span>{fmtPrice(activeBar.sma20)}</span>
                    )}
                    <X className="h-2.5 w-2.5 opacity-0 group-hover:opacity-100" aria-hidden="true" />
                  </button>
                )}
                {indicators.ema50 && (
                  <button
                    type="button"
                    onClick={() => setIndicators((p) => ({ ...p, ema50: false }))}
                    className="group flex items-center gap-1 text-[#B2B5BE] hover:text-[#F0F3FA]"
                  >
                    <span className="text-[#D97706]">EMA 50</span>
                    {activeBar?.ema50 !== undefined && (
                      <span>{fmtPrice(activeBar.ema50)}</span>
                    )}
                    <X className="h-2.5 w-2.5 opacity-0 group-hover:opacity-100" aria-hidden="true" />
                  </button>
                )}
                {indicators.ema200 && (
                  <button
                    type="button"
                    onClick={() => setIndicators((p) => ({ ...p, ema200: false }))}
                    className="group flex items-center gap-1 text-[#B2B5BE] hover:text-[#F0F3FA]"
                  >
                    <span className="text-[#B2B5BE]">EMA 200</span>
                    {activeBar?.ema200 !== undefined && (
                      <span>{fmtPrice(activeBar.ema200)}</span>
                    )}
                    <X className="h-2.5 w-2.5 opacity-0 group-hover:opacity-100" aria-hidden="true" />
                  </button>
                )}
                {indicators.bb && (
                  <button
                    type="button"
                    onClick={() => setIndicators((p) => ({ ...p, bb: false }))}
                    className="group flex items-center gap-1 text-[#B2B5BE] hover:text-[#F0F3FA]"
                  >
                    <span className="text-[#5B7CFA]">BB (20, 2)</span>
                    <X className="h-2.5 w-2.5 opacity-0 group-hover:opacity-100" aria-hidden="true" />
                  </button>
                )}
                {indicators.vwap && (
                  <button
                    type="button"
                    onClick={() => setIndicators((p) => ({ ...p, vwap: false }))}
                    className="group flex items-center gap-1 text-[#B2B5BE] hover:text-[#F0F3FA]"
                  >
                    <span className="text-[#089981]">VWAP 20</span>
                    <X className="h-2.5 w-2.5 opacity-0 group-hover:opacity-100" aria-hidden="true" />
                  </button>
                )}
                {indicators.sentiment && (
                  <button
                    type="button"
                    onClick={() => setIndicators((p) => ({ ...p, sentiment: false }))}
                    className="group flex items-center gap-1 text-[#B2B5BE] hover:text-[#F0F3FA]"
                  >
                    <span className="text-[#089981]">AI Sentiment (demo)</span>
                    <X className="h-2.5 w-2.5 opacity-0 group-hover:opacity-100" aria-hidden="true" />
                  </button>
                )}
                {indicators.rsi && (
                  <button
                    type="button"
                    onClick={() => setIndicators((p) => ({ ...p, rsi: false }))}
                    className="group flex items-center gap-1 text-[#B2B5BE] hover:text-[#F0F3FA]"
                  >
                    <span className="text-[#60A5FA]">RSI 14</span>
                    {activeBar?.rsi !== undefined && <span>{activeBar.rsi.toFixed(1)}</span>}
                    <X className="h-2.5 w-2.5 opacity-0 group-hover:opacity-100" aria-hidden="true" />
                  </button>
                )}
              </div>
            </div>

            {toolMode === "hline" && (
              <div className="pointer-events-none absolute left-1/2 top-2 z-20 -translate-x-1/2 rounded border border-[#2962FF]/60 bg-[#1E222D] px-2.5 py-1 font-mono text-[10px] text-[#F0F3FA]">
                Click chart to place horizontal level · ESC to cancel
              </div>
            )}

            {loadingBars && (
              <div className="pointer-events-none absolute inset-0 z-10 flex items-center justify-center bg-[#131722]/70 font-mono text-[11px] text-[#787B86]">
                Loading {symbol} {timeframe}…
              </div>
            )}

            <div
              ref={containerRef}
              className={cn("h-full w-full", toolMode === "hline" && "cursor-crosshair")}
            />
          </div>

          {/* Bottom Range + Collapsible Drawer */}
          <div className="shrink-0 border-t border-[#2A2E39] bg-[#131722]">
            <div className="flex h-8 items-center justify-between gap-2 px-2">
              <div className="flex items-center gap-1">
                {RANGE_PRESETS.map((r) => (
                  <button
                    key={r.label}
                    type="button"
                    onClick={() => applyRange(r.bars)}
                    className="hx-btn h-6 rounded px-2 font-mono text-[10px] font-medium text-[#787B86] hover:bg-[#1E222D] hover:text-[#F0F3FA]"
                  >
                    {r.label}
                  </button>
                ))}
                <span className="mx-1.5 h-3.5 w-px bg-[#2A2E39]" aria-hidden="true" />
                {(
                  [
                    ["tester", "Strategy Tester"],
                    ["audit", "Audit Log"],
                    ["levels", `Levels (${levels.length})`],
                  ] as Array<[BottomTab, string]>
                ).map(([tab, label]) => (
                  <button
                    key={tab}
                    type="button"
                    onClick={() => setBottomTab((prev) => (prev === tab ? "none" : tab))}
                    className={cn(
                      "hx-btn inline-flex h-6 items-center gap-1 rounded px-2 text-[11px] font-medium whitespace-nowrap",
                      bottomTab === tab
                        ? "bg-[#1E222D] text-[#F0F3FA]"
                        : "text-[#787B86] hover:bg-[#1E222D] hover:text-[#D1D4DC]"
                    )}
                  >
                    <span>{label}</span>
                    {bottomTab === tab ? (
                      <ChevronDown className="h-3 w-3" aria-hidden="true" />
                    ) : (
                      <ChevronUp className="h-3 w-3" aria-hidden="true" />
                    )}
                  </button>
                ))}
              </div>

              <div className="hidden items-center gap-3 font-mono text-[10px] text-[#787B86] sm:flex">
                <span>{utcClock}</span>
                <a
                  href="https://www.tradingview.com/lightweight-charts/"
                  target="_blank"
                  rel="noreferrer"
                  className="hover:text-[#D1D4DC]"
                >
                  TradingView Charts (Apache-2.0)
                </a>
              </div>
            </div>

            {bottomTab !== "none" && (
              <div className="h-48 overflow-y-auto border-t border-[#2A2E39] bg-[#161A25] p-3 text-[12px]">
                {bottomTab === "tester" && (
                  <div className="space-y-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <select
                        value={btStrategy}
                        onChange={(e) => setBtStrategy(e.target.value)}
                        aria-label="Quick backtest strategy"
                        className="h-7 rounded border border-[#363A45] bg-[#131722] px-2 font-mono text-[11px] text-[#F0F3FA]"
                      >
                        <option value="ts_momentum">ts_momentum</option>
                        <option value="xs_momentum_12_1">xs_momentum_12_1</option>
                        <option value="mean_reversion_rsi2">mean_reversion_rsi2</option>
                        <option value="vol_overlay">vol_overlay</option>
                        <option value="crypto_momentum_carry">crypto_momentum_carry</option>
                      </select>
                      <button
                        type="button"
                        disabled={btBusy}
                        onClick={handleQuickBacktest}
                        className="hx-btn h-7 rounded bg-[#2962FF] px-3 font-mono text-[11px] font-medium text-white hover:bg-[#1E53E5] disabled:opacity-50"
                      >
                        {btBusy ? "Running…" : `Run on ${symbol}`}
                      </button>
                      <span className="font-mono text-[10px] text-[#787B86]">
                        Next-bar fills · Alpaca equity cost model · Demo bars
                      </span>
                    </div>

                    {btResult ? (
                      <div className="grid grid-cols-2 gap-px overflow-hidden rounded border border-[#2A2E39] bg-[#2A2E39] sm:grid-cols-6">
                        {[
                          {
                            label: "Return",
                            value: fmtPct(btResult.metrics.total_return),
                            cls: btResult.metrics.total_return >= 0 ? "text-[#089981]" : "text-[#F23645]",
                          },
                          {
                            label: "Sharpe",
                            value: btResult.metrics.sharpe.toFixed(2),
                            cls: "text-[#F0F3FA]",
                          },
                          {
                            label: "DSR",
                            value: btResult.dsr.toFixed(3),
                            cls: btResult.dsr >= 0.95 ? "text-[#089981]" : "text-[#D97706]",
                          },
                          {
                            label: "Max DD",
                            value: fmtPct(btResult.metrics.max_drawdown),
                            cls: "text-[#F23645]",
                          },
                          {
                            label: "Costs",
                            value: `$${btResult.metrics.total_costs.toFixed(2)}`,
                            cls: "text-[#D1D4DC]",
                          },
                          {
                            label: "Trades",
                            value: String(btResult.metrics.total_trades),
                            cls: "text-[#D1D4DC]",
                          },
                        ].map((m) => (
                          <div key={m.label} className="bg-[#131722] px-3 py-2">
                            <div className="text-[10px] uppercase tracking-wider text-[#787B86]">
                              {m.label}
                            </div>
                            <div className={cn("mt-0.5 font-mono text-[13px] font-semibold tabular-nums", m.cls)}>
                              {m.value}
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p className="text-[11px] text-[#787B86]">
                        Run a real Phase 2 event-driven backtest on {symbol} without leaving the chart.
                      </p>
                    )}
                  </div>
                )}

                {bottomTab === "audit" && (
                  <div className="space-y-1 font-mono text-[11px]">
                    {auditEvents.length === 0 ? (
                      <p className="text-[#787B86]">No audit events recorded yet.</p>
                    ) : (
                      auditEvents.map((ev, i) => (
                        <div
                          key={`${ev.timestamp}-${i}`}
                          className="flex items-center justify-between gap-3 border-b border-[#2A2E39]/60 py-1"
                        >
                          <div className="flex min-w-0 items-center gap-2">
                            <span className="shrink-0 rounded bg-[#1E222D] px-1.5 py-px text-[10px] text-[#B2B5BE]">
                              {ev.category}
                            </span>
                            <span className="truncate text-[#D1D4DC]">{ev.action}</span>
                          </div>
                          <span className="shrink-0 text-[10px] text-[#787B86]">
                            {fmtTimestamp(ev.timestamp)}
                          </span>
                        </div>
                      ))
                    )}
                  </div>
                )}

                {bottomTab === "levels" && (
                  <div className="space-y-1 font-mono text-[11px]">
                    {levels.length === 0 ? (
                      <p className="text-[#787B86]">
                        Select the horizontal line tool in the left rail and click on the chart to pin price levels.
                      </p>
                    ) : (
                      levels.map((lvl) => (
                        <div
                          key={lvl.id}
                          className="flex items-center justify-between rounded border border-[#2A2E39] bg-[#131722] px-3 py-1.5"
                        >
                          <span className="tabular-nums text-[#F0F3FA]">
                            {symbol} · {fmtPrice(lvl.price)}
                          </span>
                          <button
                            type="button"
                            onClick={() => setLevels((p) => p.filter((x) => x.id !== lvl.id))}
                            className="text-[#787B86] hover:text-[#F23645]"
                            aria-label={`Remove level ${lvl.price}`}
                          >
                            <X className="h-3.5 w-3.5" aria-hidden="true" />
                          </button>
                        </div>
                      ))
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Right Collapsible Dock (300px, Screener + AI Analyst + Signals) */}
        {dockOpen && (
          <aside className="flex w-[300px] shrink-0 flex-col border-l border-[#2A2E39] bg-[#161A25]">
            <div className="flex h-[34px] shrink-0 items-center justify-between border-b border-[#2A2E39] px-1.5">
              <div className="flex items-center gap-0.5">
                {(
                  [
                    ["watchlist", "Watchlist"],
                    ["ai", "AI Analyst"],
                    ["signals", "Signals"],
                  ] as Array<[DockTab, string]>
                ).map(([tab, label]) => (
                  <button
                    key={tab}
                    type="button"
                    onClick={() => setDockTab(tab)}
                    className={cn(
                      "hx-btn h-6 rounded px-2 text-[11px] font-medium",
                      dockTab === tab
                        ? "bg-[#1E222D] text-[#F0F3FA]"
                        : "text-[#787B86] hover:text-[#D1D4DC]"
                    )}
                  >
                    {label}
                  </button>
                ))}
              </div>
              <button
                type="button"
                onClick={() => setDockOpen(false)}
                aria-label="Close side panel"
                className="hx-btn rounded p-1 text-[#787B86] hover:bg-[#1E222D] hover:text-[#F0F3FA]"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </div>

            {dockTab === "watchlist" && (
              <div className="flex min-h-0 flex-1 flex-col">
                <div className="space-y-1.5 border-b border-[#2A2E39] p-2">
                  <div className="relative">
                    <Search
                      className="pointer-events-none absolute left-2 top-1/2 h-3 w-3 -translate-y-1/2 text-[#787B86]"
                      aria-hidden="true"
                    />
                    <input
                      type="text"
                      value={wlFilter}
                      onChange={(e) => setWlFilter(e.target.value)}
                      placeholder="Filter symbols…"
                      aria-label="Filter watchlist"
                      className="h-7 w-full rounded border border-[#2A2E39] bg-[#131722] pl-7 pr-2 font-mono text-[11px] text-[#F0F3FA] placeholder-[#787B86] focus:border-[#2962FF] focus:outline-none"
                    />
                  </div>
                  <div className="flex gap-1">
                    {(["ALL", "ETF", "Equity", "Crypto"] as const).map((cls) => (
                      <button
                        key={cls}
                        type="button"
                        onClick={() => setWlAsset(cls)}
                        className={cn(
                          "hx-btn rounded px-1.5 py-0.5 font-mono text-[10px]",
                          wlAsset === cls
                            ? "bg-[#2962FF]/15 text-[#2962FF]"
                            : "text-[#787B86] hover:bg-[#1E222D] hover:text-[#D1D4DC]"
                        )}
                      >
                        {cls}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Sticky dense table header */}
                <div className="grid grid-cols-[1fr_54px_62px_54px] items-center gap-1 border-b border-[#2A2E39] bg-[#131722] px-2.5 py-1.5 font-mono text-[9px] uppercase tracking-wider text-[#787B86]">
                  <button
                    type="button"
                    onClick={() => toggleSort("symbol")}
                    className="flex items-center gap-0.5 text-left hover:text-[#D1D4DC]"
                  >
                    Symbol
                    <ArrowUpDown className="h-2.5 w-2.5" aria-hidden="true" />
                  </button>
                  <span className="text-center">Trend</span>
                  <button
                    type="button"
                    onClick={() => toggleSort("last")}
                    className="text-right hover:text-[#D1D4DC]"
                  >
                    Last
                  </button>
                  <button
                    type="button"
                    onClick={() => toggleSort("change_pct")}
                    className="text-right hover:text-[#D1D4DC]"
                  >
                    Chg%
                  </button>
                </div>

                <div className="min-h-0 flex-1 overflow-y-auto divide-y divide-[#2A2E39]/50">
                  {filteredWatchlist.map((item) => {
                    const active = item.symbol === symbol;
                    const up = item.change_pct >= 0;
                    return (
                      <button
                        key={item.symbol}
                        type="button"
                        onClick={() => selectSymbol(item.symbol)}
                        className={cn(
                          "hx-row grid w-full grid-cols-[1fr_54px_62px_54px] items-center gap-1 px-2.5 py-2 text-left",
                          active
                            ? "bg-[#1E222D] text-[#F0F3FA]"
                            : "hover:bg-[#1E222D]/60"
                        )}
                      >
                        <div className="min-w-0">
                          <div className="flex items-center gap-1">
                            {active && (
                              <span className="h-3 w-[2px] rounded bg-[#2962FF]" aria-hidden="true" />
                            )}
                            <span className="font-mono text-[11px] font-semibold text-[#F0F3FA]">
                              {item.symbol}
                            </span>
                          </div>
                          <div className="truncate text-[10px] text-[#787B86]">{item.name}</div>
                        </div>
                        <Sparkline values={item.sparkline} positive={up} width={50} height={18} />
                        <div className="text-right font-mono text-[11px] tabular-nums text-[#D1D4DC]">
                          {fmtPrice(item.last)}
                        </div>
                        <div
                          className={cn(
                            "text-right font-mono text-[11px] tabular-nums",
                            up ? "text-[#089981]" : "text-[#F23645]"
                          )}
                        >
                          {fmtSignedPct(item.change_pct)}
                        </div>
                      </button>
                    );
                  })}
                </div>

                {(() => {
                  const selectedItem = watchlist.find((w) => w.symbol === symbol);
                  if (!selectedItem) return null;
                  const up = selectedItem.change_pct >= 0;
                  const rangeSpan = selectedItem.high - selectedItem.low;
                  const rangePct =
                    rangeSpan > 0
                      ? Math.max(0, Math.min(100, ((selectedItem.last - selectedItem.low) / rangeSpan) * 100))
                      : 50;
                  return (
                    <div className="shrink-0 border-t border-[#2A2E39] bg-[#131722] p-3">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5">
                            <span className="font-mono text-[13px] font-semibold text-[#F0F3FA]">
                              {selectedItem.symbol}
                            </span>
                            <span className="rounded border border-[#2A2E39] bg-[#161A25] px-1 py-px font-mono text-[9px] text-[#787B86]">
                              {selectedItem.asset_class}
                            </span>
                          </div>
                          <div className="truncate text-[10px] text-[#787B86]">
                            {selectedItem.name}
                          </div>
                        </div>
                        <div className="shrink-0 text-right font-mono tabular-nums">
                          <div className="text-[13px] font-semibold text-[#F0F3FA]">
                            {fmtPrice(selectedItem.last)}
                          </div>
                          <div className={cn("text-[10px]", up ? "text-[#089981]" : "text-[#F23645]")}>
                            {up ? "+" : "−"}
                            {fmtPrice(Math.abs(selectedItem.change))} ({fmtSignedPct(selectedItem.change_pct)})
                          </div>
                        </div>
                      </div>

                      <div className="mt-2.5">
                        <div className="mb-1 flex justify-between font-mono text-[9px] tabular-nums text-[#787B86]">
                          <span>L {fmtPrice(selectedItem.low)}</span>
                          <span>Bar Range</span>
                          <span>H {fmtPrice(selectedItem.high)}</span>
                        </div>
                        <div className="relative h-1 rounded-full bg-[#2A2E39]">
                          <div
                            className="absolute top-1/2 h-2.5 w-1 -translate-x-1/2 -translate-y-1/2 rounded-sm bg-[#F0F3FA]"
                            style={{ left: `${rangePct}%` }}
                          />
                        </div>
                      </div>

                      <div className="mt-2.5 grid grid-cols-3 gap-2 border-t border-[#2A2E39]/70 pt-2 font-mono text-[10px] tabular-nums">
                        <div>
                          <div className="text-[9px] text-[#787B86]">VOL</div>
                          <div className="text-[#D1D4DC]">{fmtVolume(selectedItem.volume)}</div>
                        </div>
                        <div>
                          <div className="text-[9px] text-[#787B86]">RVOL</div>
                          <div className={selectedItem.rvol >= 1.5 ? "text-[#D97706]" : "text-[#D1D4DC]"}>
                            {selectedItem.rvol.toFixed(2)}×
                          </div>
                        </div>
                        <div className="text-right">
                          <div className="text-[9px] text-[#787B86]">RSI 14</div>
                          <div
                            className={
                              selectedItem.rsi14 >= 70
                                ? "text-[#F23645]"
                                : selectedItem.rsi14 <= 30
                                  ? "text-[#089981]"
                                  : "text-[#D1D4DC]"
                            }
                          >
                            {selectedItem.rsi14.toFixed(1)}
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                })()}

                <div className="border-t border-[#2A2E39] px-2.5 py-1.5 font-mono text-[10px] text-[#787B86]">
                  Metrics from demo bars · Connect feed for live quotes
                </div>
              </div>
            )}

            {dockTab === "ai" && (
              <div className="flex min-h-0 flex-1 flex-col">
                <div className="border-b border-[#2A2E39] px-3 py-2 text-[11px]">
                  <div className="font-medium text-[#F0F3FA]">Research Assistant · {symbol}</div>
                  <div className="mt-0.5 text-[10px] text-[#787B86]">
                    Analysts propose hypotheses &amp; features only — never orders.
                  </div>
                </div>
                <div className="min-h-0 flex-1 space-y-2 overflow-y-auto p-3 text-[11px]">
                  {aiMessages.length === 0 ? (
                    <div className="space-y-2 text-[#787B86]">
                      <p className="leading-relaxed">
                        Ask for falsifiable research ideas on <span className="font-mono text-[#D1D4DC]">{symbol}</span> ({timeframe}).
                      </p>
                      {[
                        `Test a vol-scaled trend filter on ${symbol}`,
                        `Compare RSI(2) mean reversion vs buy-and-hold`,
                      ].map((prompt) => (
                        <button
                          key={prompt}
                          type="button"
                          onClick={() => setAiQuestion(prompt)}
                          className="hx-btn block w-full rounded border border-[#2A2E39] bg-[#131722] px-2.5 py-1.5 text-left text-[11px] text-[#B2B5BE] hover:border-[#363A45] hover:text-[#F0F3FA]"
                        >
                          {prompt}
                        </button>
                      ))}
                    </div>
                  ) : (
                    aiMessages.map((m, i) => (
                      <div
                        key={i}
                        className={cn(
                          "rounded px-2.5 py-2 leading-relaxed",
                          m.role === "user"
                            ? "bg-[#1E222D] text-[#F0F3FA]"
                            : "border border-[#2A2E39] bg-[#131722] text-[#D1D4DC]"
                        )}
                      >
                        <div className="mb-0.5 font-mono text-[9px] uppercase text-[#787B86]">
                          {m.role === "user" ? "You" : "Analyst"}
                        </div>
                        {m.text}
                      </div>
                    ))
                  )}
                </div>
                <form onSubmit={handleAskAi} className="flex gap-1.5 border-t border-[#2A2E39] p-2">
                  <input
                    value={aiQuestion}
                    onChange={(e) => setAiQuestion(e.target.value)}
                    placeholder={`Ask about ${symbol}…`}
                    className="h-8 min-w-0 flex-1 rounded border border-[#2A2E39] bg-[#131722] px-2.5 text-[11px] text-[#F0F3FA] placeholder-[#787B86] focus:border-[#2962FF] focus:outline-none"
                  />
                  <button
                    type="submit"
                    disabled={aiBusy}
                    className="hx-btn h-8 rounded bg-[#2962FF] px-3 text-[11px] font-medium text-white hover:bg-[#1E53E5] disabled:opacity-50"
                  >
                    Ask
                  </button>
                </form>
              </div>
            )}

            {dockTab === "signals" && (
              <div className="min-h-0 flex-1 overflow-y-auto p-3 text-[12px]">
                <div className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-[#787B86]">
                  Deterministic Telemetry · {symbol}
                </div>
                {telemetry ? (
                  <div className="divide-y divide-[#2A2E39] font-mono text-[11px] tabular-nums">
                    {[
                      {
                        k: "Trend vs SMA 20",
                        v: telemetry.sma20
                          ? telemetry.last.close >= telemetry.sma20
                            ? "ABOVE"
                            : "BELOW"
                          : "—",
                        cls:
                          telemetry.sma20 && telemetry.last.close >= telemetry.sma20
                            ? "text-[#089981]"
                            : "text-[#F23645]",
                      },
                      {
                        k: "Trend vs EMA 50",
                        v: telemetry.ema50
                          ? telemetry.last.close >= telemetry.ema50
                            ? "ABOVE"
                            : "BELOW"
                          : "—",
                        cls:
                          telemetry.ema50 && telemetry.last.close >= telemetry.ema50
                            ? "text-[#089981]"
                            : "text-[#F23645]",
                      },
                      {
                        k: "RSI (14)",
                        v: telemetry.rsi14.toFixed(1),
                        cls:
                          telemetry.rsi14 >= 70
                            ? "text-[#F23645]"
                            : telemetry.rsi14 <= 30
                              ? "text-[#089981]"
                              : "text-[#F0F3FA]",
                      },
                      {
                        k: "Bollinger %B",
                        v: `${telemetry.bbPos.toFixed(1)}%`,
                        cls: "text-[#F0F3FA]",
                      },
                      {
                        k: "20-Bar Ann. Vol",
                        v: `${(telemetry.annVol * 100).toFixed(1)}%`,
                        cls: "text-[#F0F3FA]",
                      },
                      {
                        k: "Rel. Volume (RVOL)",
                        v: `${telemetry.rvol.toFixed(2)}×`,
                        cls: telemetry.rvol >= 1.5 ? "text-[#D97706]" : "text-[#D1D4DC]",
                      },
                    ].map((row) => (
                      <div key={row.k} className="flex items-center justify-between py-2">
                        <span className="font-sans text-[11px] text-[#787B86]">{row.k}</span>
                        <span className={cn("font-semibold", row.cls)}>{row.v}</span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-[11px] text-[#787B86]">Waiting for bars…</p>
                )}
                <p className="mt-3 rounded border border-[#2A2E39] bg-[#131722] p-2 text-[10px] leading-relaxed text-[#787B86]">
                  Computed client-side from displayed bars. Demo data until market store is populated.
                </p>
              </div>
            )}
          </aside>
        )}
      </div>
    </div>
  );
}
