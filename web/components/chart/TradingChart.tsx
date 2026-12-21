"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Activity,
  ArrowUpDown,
  Bot,
  ChevronDown,
  ChevronUp,
  Columns2,
  Crosshair,
  Download,
  GitCompare,
  List,
  Magnet,
  Maximize2,
  Minus,
  Rows2,
  Search,
  SlidersHorizontal,
  Square,
  Trash2,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { Sparkline } from "@/components/Sparkline";
import { useToast } from "@/components/ToastProvider";
import {
  ChartPane,
  type ChartPaneHandle,
  type ChartStyle,
  type IndicatorState,
  type ToolMode,
  type UserLevel,
} from "@/components/chart/ChartPane";
import {
  fetchAudit,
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
import {
  barsToCsv,
  calcAtr,
  calcBollinger,
  calcEma,
  calcMacd,
  calcRsi,
  calcSma,
} from "@/lib/indicators";
import { cn, fmtPct, fmtPrice, fmtSignedPct, fmtTimestamp, fmtVolume } from "@/lib/format";

const TIMEFRAMES: Timeframe[] = ["1m", "5m", "15m", "1h", "4h", "1D", "1W"];
const RANGE_PRESETS: Array<{ label: string; bars: number | null }> = [
  { label: "1M", bars: 22 },
  { label: "3M", bars: 66 },
  { label: "6M", bars: 132 },
  { label: "1Y", bars: 252 },
  { label: "ALL", bars: null },
];

type LayoutMode = "1" | "2v" | "2h";
type DockTab = "watchlist" | "ai" | "signals";
type BottomTab = "none" | "tester" | "audit" | "levels";
type SortField = "symbol" | "last" | "change_pct" | "rvol";

interface PaneConfig {
  id: string;
  symbol: string;
  timeframe: Timeframe;
  chartStyle: ChartStyle;
  indicators: IndicatorState;
  compareSymbol: string | null;
  logScale: boolean;
  levels: UserLevel[];
}

const DEFAULT_INDICATORS: IndicatorState = {
  sma20: true,
  ema50: true,
  ema200: false,
  bb: false,
  vwap: false,
  rsi: false,
  macd: false,
  sentiment: false,
  markers: true,
};

const DOCK_WIDTH_KEY = "helix.chart.dockWidth";
const BOTTOM_HEIGHT_KEY = "helix.chart.bottomHeight";

export function TradingChart() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const urlSymbol = searchParams.get("symbol");
  const toast = useToast();

  const paneRefs = useRef<Record<string, ChartPaneHandle | null>>({});

  const [layout, setLayout] = useState<LayoutMode>("1");
  const [activePaneId, setActivePaneId] = useState("p1");
  const [panes, setPanes] = useState<[PaneConfig, PaneConfig]>([
    {
      id: "p1",
      symbol: (urlSymbol || "SPY").toUpperCase(),
      timeframe: "1D",
      chartStyle: "candles",
      indicators: { ...DEFAULT_INDICATORS },
      compareSymbol: null,
      logScale: false,
      levels: [],
    },
    {
      id: "p2",
      symbol: "QQQ",
      timeframe: "1D",
      chartStyle: "candles",
      indicators: { ...DEFAULT_INDICATORS, markers: false },
      compareSymbol: null,
      logScale: false,
      levels: [],
    },
  ]);

  const [count, setCount] = useState(500);
  const [magnet, setMagnet] = useState(false);
  const [toolMode, setToolMode] = useState<ToolMode>("crosshair");

  const [indMenuOpen, setIndMenuOpen] = useState(false);
  const [symMenuOpen, setSymMenuOpen] = useState(false);
  const [cmpMenuOpen, setCmpMenuOpen] = useState(false);
  const [symFilter, setSymFilter] = useState("");
  const [dockOpen, setDockOpen] = useState(true);
  const [dockTab, setDockTab] = useState<DockTab>("watchlist");
  const [bottomTab, setBottomTab] = useState<BottomTab>("none");

  // Resizable panel dimensions persisted to localStorage
  const [dockWidth, setDockWidth] = useState(300);
  const [bottomHeight, setBottomHeight] = useState(196);

  const [activeBars, setActiveBars] = useState<BarItem[]>([]);
  const [renderMeta, setRenderMeta] = useState<{ bars: number; renderMs: number; demo: boolean } | null>(null);
  const [wsStatus, setWsStatus] = useState<"connecting" | "live" | "offline">("connecting");

  const [watchlist, setWatchlist] = useState<WatchlistItem[]>([]);
  const [wlFilter, setWlFilter] = useState("");
  const [wlAsset, setWlAsset] = useState<"ALL" | "ETF" | "Equity" | "Crypto">("ALL");
  const [sortField, setSortField] = useState<SortField>("symbol");
  const [sortAsc, setSortAsc] = useState(true);

  const [aiQuestion, setAiQuestion] = useState("");
  const [aiMessages, setAiMessages] = useState<Array<{ role: string; text: string }>>([]);
  const [aiBusy, setAiBusy] = useState(false);

  const [btStrategy, setBtStrategy] = useState("ts_momentum");
  const [btBusy, setBtBusy] = useState(false);
  const [btResult, setBtResult] = useState<BacktestRun | null>(null);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [utcClock, setUtcClock] = useState("");

  const activePane = panes.find((p) => p.id === activePaneId) ?? panes[0];

  const updateActivePane = useCallback(
    (updater: (prev: PaneConfig) => PaneConfig) => {
      setPanes((prev) =>
        prev[0].id === activePaneId
          ? [updater(prev[0]), prev[1]]
          : [prev[0], updater(prev[1])]
      );
    },
    [activePaneId]
  );

  // Restore saved panel sizes
  useEffect(() => {
    try {
      const dw = Number(window.localStorage.getItem(DOCK_WIDTH_KEY));
      if (Number.isFinite(dw) && dw >= 240 && dw <= 480) setDockWidth(dw);
      const bh = Number(window.localStorage.getItem(BOTTOM_HEIGHT_KEY));
      if (Number.isFinite(bh) && bh >= 140 && bh <= 360) setBottomHeight(bh);
    } catch {
      // ignore storage errors
    }
  }, []);

  // Sync URL symbol into pane 1
  useEffect(() => {
    if (!urlSymbol) return;
    const upper = urlSymbol.toUpperCase();
    setPanes((prev) =>
      prev[0].symbol === upper ? prev : [{ ...prev[0], symbol: upper }, prev[1]]
    );
  }, [urlSymbol]);

  const selectSymbol = useCallback(
    (next: string) => {
      const upper = next.toUpperCase();
      updateActivePane((p) => ({ ...p, symbol: upper, levels: [] }));
      setSymMenuOpen(false);
      setSymFilter("");
      if (activePaneId === "p1") {
        router.replace(`/chart?symbol=${encodeURIComponent(upper)}`, { scroll: false });
      }
    },
    [activePaneId, router, updateActivePane]
  );

  const toggleIndicator = useCallback(
    (key: keyof IndicatorState, forced?: boolean) => {
      updateActivePane((p) => {
        const val = forced !== undefined ? forced : !p.indicators[key];
        const next = { ...p.indicators, [key]: val };
        if (key === "rsi" && val) {
          next.macd = false;
          next.sentiment = false;
        }
        if (key === "macd" && val) {
          next.rsi = false;
          next.sentiment = false;
        }
        if (key === "sentiment" && val) {
          next.rsi = false;
          next.macd = false;
        }
        return { ...p, indicators: next };
      });
    },
    [updateActivePane]
  );

  // Power-user keyboard shortcuts
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      const target = e.target as HTMLElement | null;
      const inInput =
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable);

      if (e.key === "Escape") {
        setIndMenuOpen(false);
        setSymMenuOpen(false);
        setCmpMenuOpen(false);
        setToolMode("crosshair");
        return;
      }
      if (inInput || e.metaKey || e.ctrlKey || e.altKey) return;

      const idx = Number(e.key) - 1;
      if (idx >= 0 && idx < TIMEFRAMES.length) {
        const tf = TIMEFRAMES[idx];
        updateActivePane((p) => ({ ...p, timeframe: tf }));
        toast.push(`Timeframe → ${tf}`, "info");
        return;
      }
      const lower = e.key.toLowerCase();
      if (lower === "l") {
        updateActivePane((p) => ({ ...p, logScale: !p.logScale }));
      } else if (lower === "m") {
        setMagnet((m) => !m);
      } else if (lower === "h") {
        setToolMode((m) => (m === "hline" ? "crosshair" : "hline"));
      } else if (lower === "f") {
        paneRefs.current[activePaneId]?.applyRange(null);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activePaneId, toast, updateActivePane]);

  useEffect(() => {
    const tick = () => setUtcClock(new Date().toISOString().slice(11, 19) + " UTC");
    tick();
    const id = window.setInterval(tick, 1000);
    return () => window.clearInterval(id);
  }, []);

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
    fetchWatchlist()
      .then((res) => setWatchlist(res.items))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (bottomTab !== "audit") return;
    fetchAudit("all")
      .then((res) => setAuditEvents(res.events.slice(0, 40)))
      .catch(() => {});
  }, [bottomTab]);

  // Drag resize handlers
  function startDockResize(e: React.MouseEvent) {
    e.preventDefault();
    const startX = e.clientX;
    const startW = dockWidth;
    document.body.style.userSelect = "none";
    document.body.style.cursor = "col-resize";

    const onMove = (ev: MouseEvent) => {
      const next = Math.max(240, Math.min(480, startW + (startX - ev.clientX)));
      setDockWidth(next);
    };
    const onUp = () => {
      document.body.style.userSelect = "";
      document.body.style.cursor = "";
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
      try {
        setDockWidth((w) => {
          window.localStorage.setItem(DOCK_WIDTH_KEY, String(w));
          return w;
        });
      } catch {
        // ignore storage errors
      }
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  }

  function startBottomResize(e: React.MouseEvent) {
    e.preventDefault();
    const startY = e.clientY;
    const startH = bottomHeight;
    document.body.style.userSelect = "none";
    document.body.style.cursor = "row-resize";

    const onMove = (ev: MouseEvent) => {
      const next = Math.max(140, Math.min(360, startH + (startY - ev.clientY)));
      setBottomHeight(next);
    };
    const onUp = () => {
      document.body.style.userSelect = "";
      document.body.style.cursor = "";
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
      try {
        setBottomHeight((h) => {
          window.localStorage.setItem(BOTTOM_HEIGHT_KEY, String(h));
          return h;
        });
      } catch {
        // ignore storage errors
      }
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  }

  function exportCsv() {
    const data = paneRefs.current[activePaneId]?.getBars() ?? activeBars;
    if (data.length === 0) {
      toast.push("No bars loaded to export", "error");
      return;
    }
    const csv = barsToCsv(activePane.symbol, activePane.timeframe, data);
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${activePane.symbol.replace("/", "_")}_${activePane.timeframe}.csv`;
    a.click();
    URL.revokeObjectURL(url);
    toast.push(`Exported ${data.length.toLocaleString()} bars to CSV`, "success");
  }

  async function handleQuickBacktest() {
    setBtBusy(true);
    try {
      const res = await launchBacktest(btStrategy, activePane.symbol, 360);
      setBtResult(res);
      toast.push(
        `${btStrategy} on ${activePane.symbol}: Sharpe ${res.metrics.sharpe.toFixed(2)}`,
        "success"
      );
    } catch (err: unknown) {
      toast.push(err instanceof Error ? err.message : "Backtest failed", "error");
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
      const res = await sendAiChat(`[${activePane.symbol} ${activePane.timeframe}] ${q}`);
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

  // Deterministic telemetry for Signals dock tab
  const telemetry = useMemo(() => {
    if (activeBars.length < 30) return null;
    const last = activeBars[activeBars.length - 1];
    const sma20 = calcSma(activeBars, 20).slice(-1)[0]?.value;
    const ema50 = calcEma(activeBars, 50).slice(-1)[0]?.value;
    const rsi14 = calcRsi(activeBars, 14).slice(-1)[0]?.value ?? 50;
    const macdObj = calcMacd(activeBars);
    const macdLast = macdObj.macd.slice(-1)[0]?.value;
    const histLast = macdObj.hist.slice(-1)[0]?.value;
    const atrObj = calcAtr(activeBars, 14);
    const bb = calcBollinger(activeBars, 20, 2);
    const upper = bb.upper.slice(-1)[0]?.value ?? last.close;
    const lower = bb.lower.slice(-1)[0]?.value ?? last.close;
    const bbPos = upper > lower ? ((last.close - lower) / (upper - lower)) * 100 : 50;

    const rets: number[] = [];
    for (let i = Math.max(1, activeBars.length - 20); i < activeBars.length; i += 1) {
      if (activeBars[i - 1].close > 0) {
        rets.push(Math.log(activeBars[i].close / activeBars[i - 1].close));
      }
    }
    const meanR = rets.reduce((a, b) => a + b, 0) / (rets.length || 1);
    const varR =
      rets.reduce((a, b) => a + (b - meanR) * (b - meanR), 0) / Math.max(1, rets.length - 1);
    const annVol = Math.sqrt(varR) * Math.sqrt(252);

    const avgVol =
      activeBars.slice(-21, -1).reduce((a, b) => a + b.volume, 0) /
      Math.min(20, activeBars.length - 1);
    const rvol = avgVol > 0 ? last.volume / avgVol : 1;

    return { last, sma20, ema50, rsi14, macdLast, histLast, atrObj, bbPos, annVol, rvol };
  }, [activeBars]);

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

  const activeIndCount = Object.values(activePane.indicators).filter(Boolean).length;
  const symMatches = watchlist.filter((s) => {
    const q = symFilter.trim().toLowerCase();
    return !q || s.symbol.toLowerCase().includes(q) || s.name.toLowerCase().includes(q);
  });
  const visiblePanes = layout === "1" ? [panes[0]] : panes;

  return (
    <div className="flex h-full w-full flex-col overflow-hidden bg-[#131722]">
      <h1 className="sr-only">Chart Terminal — {activePane.symbol}</h1>

      {/* 38px Supercharts Header Toolbar */}
      <div className="relative z-20 flex h-[38px] shrink-0 items-center justify-between gap-2 border-b border-[#2A2E39] bg-[#131722] px-2">
        <div className="flex min-w-0 items-center gap-1">
          {/* Symbol picker */}
          <div className="relative">
            <button
              type="button"
              onClick={() => {
                setSymMenuOpen((p) => !p);
                setIndMenuOpen(false);
                setCmpMenuOpen(false);
              }}
              className="hx-btn flex h-7 items-center gap-1.5 rounded px-2 text-[12px] font-semibold text-[#F0F3FA] hover:bg-[#1E222D]"
            >
              <Search className="h-3.5 w-3.5 text-[#787B86]" strokeWidth={1.6} aria-hidden="true" />
              <span className="font-mono tracking-tight">{activePane.symbol}</span>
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
                    className="w-full rounded border border-[#363A45] bg-[#131722] px-2.5 py-1 font-mono text-[12px] text-[#F0F3FA] placeholder-[#787B86]"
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
                        item.symbol === activePane.symbol
                          ? "bg-[#2A2E39] text-[#F0F3FA]"
                          : "text-[#D1D4DC] hover:bg-[#2A2E39]/70"
                      )}
                    >
                      <span className="min-w-0">
                        <span className="block font-mono font-semibold">{item.symbol}</span>
                        <span className="block truncate text-[10px] text-[#787B86]">{item.name}</span>
                      </span>
                      <span className="shrink-0 text-right font-mono text-[11px] tabular-nums">
                        <span className="block text-[#D1D4DC]">{fmtPrice(item.last)}</span>
                        <span className={item.change_pct >= 0 ? "text-[#089981]" : "text-[#F23645]"}>
                          {fmtSignedPct(item.change_pct)}
                        </span>
                      </span>
                    </button>
                  ))}
                  {symFilter.trim() &&
                    !symMatches.some((s) => s.symbol.toUpperCase() === symFilter.trim().toUpperCase()) && (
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

          {/* Timeframes */}
          <div className="flex items-center gap-0.5" role="group" aria-label="Timeframe">
            {TIMEFRAMES.map((tf) => (
              <button
                key={tf}
                type="button"
                onClick={() => updateActivePane((p) => ({ ...p, timeframe: tf }))}
                className={cn(
                  "hx-btn h-7 rounded px-2 font-mono text-[11px] font-medium whitespace-nowrap",
                  activePane.timeframe === tf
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
                onClick={() => updateActivePane((p) => ({ ...p, chartStyle: style }))}
                className={cn(
                  "hx-btn h-7 rounded px-2 text-[11px] capitalize",
                  activePane.chartStyle === style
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
                setCmpMenuOpen(false);
              }}
              className="hx-btn flex h-7 items-center gap-1.5 rounded px-2 text-[11px] font-medium text-[#D1D4DC] hover:bg-[#1E222D] whitespace-nowrap"
            >
              <SlidersHorizontal className="h-3.5 w-3.5 text-[#787B86]" strokeWidth={1.6} aria-hidden="true" />
              <span className="hidden md:inline">Indicators</span>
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
                    ["rsi", "RSI (14) Pane", "#60A5FA"],
                    ["macd", "MACD (12, 26, 9) Pane", "#2962FF"],
                    ["sentiment", "AI Sentiment (demo)", "#089981"],
                    ["markers", "Trade Markers (demo)", "#D1D4DC"],
                  ] as Array<[keyof IndicatorState, string, string]>
                ).map(([key, label, swatch]) => (
                  <label
                    key={key}
                    className="hx-row flex cursor-pointer items-center justify-between rounded px-2 py-1.5 text-[12px] text-[#D1D4DC] hover:bg-[#2A2E39]"
                  >
                    <span className="flex items-center gap-2">
                      <span className="h-2 w-2 rounded-full" style={{ backgroundColor: swatch }} aria-hidden="true" />
                      <span>{label}</span>
                    </span>
                    <input
                      type="checkbox"
                      checked={activePane.indicators[key]}
                      onChange={(e) => toggleIndicator(key, e.target.checked)}
                      className="h-3.5 w-3.5 rounded accent-[#2962FF]"
                    />
                  </label>
                ))}
              </div>
            )}
          </div>

          {/* Compare Overlay Picker */}
          <div className="relative hidden sm:block">
            <button
              type="button"
              onClick={() => {
                setCmpMenuOpen((p) => !p);
                setIndMenuOpen(false);
                setSymMenuOpen(false);
              }}
              aria-label="Compare symbol overlay"
              title="Overlay relative % return"
              className={cn(
                "hx-btn flex h-7 items-center gap-1 rounded px-2 text-[11px] font-medium whitespace-nowrap",
                activePane.compareSymbol
                  ? "bg-[#EAB308]/15 text-[#EAB308]"
                  : "text-[#B2B5BE] hover:bg-[#1E222D] hover:text-[#F0F3FA]"
              )}
            >
              <GitCompare className="h-3.5 w-3.5" strokeWidth={1.6} aria-hidden="true" />
              <span className="hidden lg:inline">
                {activePane.compareSymbol ? `vs ${activePane.compareSymbol}` : "Compare"}
              </span>
            </button>

            {cmpMenuOpen && (
              <div className="absolute left-0 top-8 z-40 w-44 rounded-md border border-[#363A45] bg-[#1E222D] p-1">
                {activePane.compareSymbol && (
                  <button
                    type="button"
                    onClick={() => {
                      updateActivePane((p) => ({ ...p, compareSymbol: null }));
                      setCmpMenuOpen(false);
                    }}
                    className="hx-row w-full rounded px-2.5 py-1.5 text-left text-[11px] text-[#F23645] hover:bg-[#2A2E39]"
                  >
                    Clear comparison
                  </button>
                )}
                {watchlist
                  .filter((w) => w.symbol !== activePane.symbol)
                  .slice(0, 8)
                  .map((item) => (
                    <button
                      key={item.symbol}
                      type="button"
                      onClick={() => {
                        updateActivePane((p) => ({ ...p, compareSymbol: item.symbol }));
                        setCmpMenuOpen(false);
                        toast.push(`Comparing ${activePane.symbol} vs ${item.symbol}`, "info");
                      }}
                      className="hx-row flex w-full items-center justify-between rounded px-2.5 py-1.5 font-mono text-[11px] text-[#D1D4DC] hover:bg-[#2A2E39]"
                    >
                      <span>{item.symbol}</span>
                      <span className="text-[10px] text-[#787B86]">{item.asset_class}</span>
                    </button>
                  ))}
              </div>
            )}
          </div>
        </div>

        {/* Right Controls: Split Layout, Bar Depth, LOG, Export, WS, Dock Switcher */}
        <div className="flex shrink-0 items-center gap-1">
          {/* Split Layout Switcher (1 / 2V / 2H) */}
          <div className="hidden items-center gap-0.5 rounded border border-[#2A2E39] bg-[#161A25] p-0.5 md:flex" role="group" aria-label="Chart layout">
            {(
              [
                ["1", Square, "Single chart"],
                ["2v", Columns2, "Split vertical"],
                ["2h", Rows2, "Split horizontal"],
              ] as Array<[LayoutMode, typeof Square, string]>
            ).map(([mode, Icon, label]) => (
              <button
                key={mode}
                type="button"
                aria-label={label}
                title={label}
                onClick={() => {
                  setLayout(mode);
                  if (mode === "1") setActivePaneId("p1");
                }}
                className={cn(
                  "hx-btn flex h-6 w-6 items-center justify-center rounded",
                  layout === mode
                    ? "bg-[#2A2E39] text-[#F0F3FA]"
                    : "text-[#787B86] hover:text-[#D1D4DC]"
                )}
              >
                <Icon className="h-3.5 w-3.5" strokeWidth={1.6} aria-hidden="true" />
              </button>
            ))}
          </div>

          <select
            value={count}
            onChange={(e) => setCount(Number(e.target.value))}
            aria-label="Bar count"
            className="h-7 rounded border border-[#2A2E39] bg-[#161A25] px-1.5 font-mono text-[10px] text-[#B2B5BE]"
          >
            <option value={500}>500</option>
            <option value={5000}>5k</option>
            <option value={100000}>100k</option>
          </select>

          <button
            type="button"
            onClick={() => updateActivePane((p) => ({ ...p, logScale: !p.logScale }))}
            title="Toggle log scale (L)"
            className={cn(
              "hx-btn hidden h-7 rounded px-1.5 font-mono text-[10px] font-medium md:inline-flex md:items-center",
              activePane.logScale
                ? "bg-[#2962FF]/15 text-[#2962FF]"
                : "text-[#787B86] hover:bg-[#1E222D] hover:text-[#D1D4DC]"
            )}
          >
            LOG
          </button>

          <button
            type="button"
            onClick={exportCsv}
            aria-label="Export OHLCV CSV"
            title="Export active bars as CSV"
            className="hx-btn hidden h-7 w-7 items-center justify-center rounded text-[#787B86] hover:bg-[#1E222D] hover:text-[#F0F3FA] sm:inline-flex"
          >
            <Download className="h-3.5 w-3.5" strokeWidth={1.6} aria-hidden="true" />
          </button>

          <div
            className="hidden items-center gap-1 rounded px-1.5 font-mono text-[10px] xl:flex"
            title="WebSocket status & render latency"
          >
            <span
              className={cn(
                "h-1.5 w-1.5 rounded-full",
                wsStatus === "live" ? "bg-[#089981]" : wsStatus === "connecting" ? "bg-[#D97706]" : "bg-[#787B86]"
              )}
              aria-hidden="true"
            />
            <span className="text-[#B2B5BE]">
              {wsStatus.toUpperCase()}
              {renderMeta ? ` · ${renderMeta.renderMs}ms` : ""}
            </span>
          </div>

          <span className="mx-0.5 h-4 w-px bg-[#2A2E39]" aria-hidden="true" />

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

      {/* Main Split Workspace */}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        {/* 42px Left Tool Rail */}
        <div className="flex w-[42px] shrink-0 flex-col items-center gap-1 border-r border-[#2A2E39] bg-[#131722] py-2">
          <button
            type="button"
            title="Crosshair (Esc)"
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
            title="Horizontal price level (H)"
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
            title="Magnet mode (M)"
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
            onClick={() => paneRefs.current[activePaneId]?.zoom(0.7)}
            className="hx-btn flex h-8 w-8 items-center justify-center rounded text-[#787B86] hover:bg-[#1E222D] hover:text-[#D1D4DC]"
          >
            <ZoomIn className="h-4 w-4" strokeWidth={1.6} aria-hidden="true" />
          </button>

          <button
            type="button"
            title="Zoom out"
            aria-label="Zoom out"
            onClick={() => paneRefs.current[activePaneId]?.zoom(1.4)}
            className="hx-btn flex h-8 w-8 items-center justify-center rounded text-[#787B86] hover:bg-[#1E222D] hover:text-[#D1D4DC]"
          >
            <ZoomOut className="h-4 w-4" strokeWidth={1.6} aria-hidden="true" />
          </button>

          <button
            type="button"
            title="Fit all bars (F)"
            aria-label="Fit all bars"
            onClick={() => paneRefs.current[activePaneId]?.applyRange(null)}
            className="hx-btn flex h-8 w-8 items-center justify-center rounded text-[#787B86] hover:bg-[#1E222D] hover:text-[#D1D4DC]"
          >
            <Maximize2 className="h-3.5 w-3.5" strokeWidth={1.6} aria-hidden="true" />
          </button>

          {activePane.levels.length > 0 && (
            <>
              <span className="my-1 h-px w-5 bg-[#2A2E39]" aria-hidden="true" />
              <button
                type="button"
                title={`Clear ${activePane.levels.length} level(s)`}
                aria-label="Clear drawn price levels"
                onClick={() => {
                  updateActivePane((p) => ({ ...p, levels: [] }));
                  toast.push(`Cleared levels on ${activePane.symbol}`, "info");
                }}
                className="hx-btn relative flex h-8 w-8 items-center justify-center rounded text-[#787B86] hover:bg-[#1E222D] hover:text-[#F23645]"
              >
                <Trash2 className="h-3.5 w-3.5" strokeWidth={1.6} aria-hidden="true" />
                <span className="absolute right-0.5 top-0.5 rounded bg-[#2962FF] px-1 font-mono text-[8px] font-semibold leading-tight text-white">
                  {activePane.levels.length}
                </span>
              </button>
            </>
          )}
        </div>

        {/* Center Multi-Chart Grid + Bottom Resizable Drawer */}
        <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
          <div
            className={cn(
              "grid min-h-0 flex-1 gap-px bg-[#2A2E39]",
              layout === "2v"
                ? "grid-cols-2 grid-rows-1"
                : layout === "2h"
                  ? "grid-cols-1 grid-rows-2"
                  : "grid-cols-1 grid-rows-1"
            )}
          >
            {visiblePanes.map((pane) => (
              <ChartPane
                key={pane.id}
                ref={(handle) => {
                  paneRefs.current[pane.id] = handle;
                }}
                paneId={pane.id}
                symbol={pane.symbol}
                timeframe={pane.timeframe}
                count={count}
                chartStyle={pane.chartStyle}
                indicators={pane.indicators}
                compareSymbol={pane.compareSymbol}
                logScale={pane.logScale}
                magnet={magnet}
                toolMode={toolMode}
                levels={pane.levels}
                active={pane.id === activePaneId}
                showActiveRing={layout !== "1"}
                onActivate={() => setActivePaneId(pane.id)}
                onAddLevel={(price) => {
                  setPanes((prev) =>
                    prev[0].id === pane.id
                      ? [{ ...prev[0], levels: [...prev[0].levels, { id: `lvl-${Date.now()}`, price }] }, prev[1]]
                      : [prev[0], { ...prev[1], levels: [...prev[1].levels, { id: `lvl-${Date.now()}`, price }] }]
                  );
                  setToolMode("crosshair");
                  toast.push(`Pinned level ${pane.symbol} @ ${fmtPrice(price)}`, "info");
                }}
                onToggleIndicator={(k) => {
                  setActivePaneId(pane.id);
                  setPanes((prev) => {
                    const idx = prev[0].id === pane.id ? 0 : 1;
                    const p = prev[idx];
                    const updated: PaneConfig = {
                      ...p,
                      indicators: { ...p.indicators, [k]: false },
                    };
                    return idx === 0 ? [updated, prev[1]] : [prev[0], updated];
                  });
                }}
                onClearCompare={() =>
                  setPanes((prev) =>
                    prev[0].id === pane.id
                      ? [{ ...prev[0], compareSymbol: null }, prev[1]]
                      : [prev[0], { ...prev[1], compareSymbol: null }]
                  )
                }
                onBarsLoaded={(b, ms, demoFlag) => {
                  if (pane.id === activePaneId) {
                    setActiveBars(b);
                    setRenderMeta({ bars: b.length, renderMs: ms, demo: demoFlag });
                  }
                }}
              />
            ))}
          </div>

          {/* Drag handle for bottom drawer */}
          {bottomTab !== "none" && (
            <div
              role="separator"
              aria-orientation="horizontal"
              aria-label="Resize bottom panel"
              onMouseDown={startBottomResize}
              className="h-1 shrink-0 cursor-row-resize bg-[#2A2E39] hover:bg-[#2962FF]"
            />
          )}

          {/* Bottom Bar + Drawer */}
          <div className="shrink-0 border-t border-[#2A2E39] bg-[#131722]">
            <div className="flex h-8 items-center justify-between gap-2 px-2">
              <div className="flex items-center gap-1">
                {RANGE_PRESETS.map((r) => (
                  <button
                    key={r.label}
                    type="button"
                    onClick={() => paneRefs.current[activePaneId]?.applyRange(r.bars)}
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
                    ["levels", `Levels (${activePane.levels.length})`],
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
              <div
                style={{ height: bottomHeight }}
                className="overflow-y-auto border-t border-[#2A2E39] bg-[#161A25] p-3 text-[12px]"
              >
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
                        {btBusy ? "Running…" : `Run on ${activePane.symbol}`}
                      </button>
                      <span className="font-mono text-[10px] text-[#787B86]">
                        Next-bar fills · Alpaca equity cost model · Demo bars
                      </span>
                    </div>

                    {btResult ? (
                      <div className="grid grid-cols-2 gap-px overflow-hidden rounded border border-[#2A2E39] bg-[#2A2E39] sm:grid-cols-6">
                        {[
                          { label: "Return", value: fmtPct(btResult.metrics.total_return), cls: btResult.metrics.total_return >= 0 ? "text-[#089981]" : "text-[#F23645]" },
                          { label: "Sharpe", value: btResult.metrics.sharpe.toFixed(2), cls: "text-[#F0F3FA]" },
                          { label: "DSR", value: btResult.dsr.toFixed(3), cls: btResult.dsr >= 0.95 ? "text-[#089981]" : "text-[#D97706]" },
                          { label: "Max DD", value: fmtPct(btResult.metrics.max_drawdown), cls: "text-[#F23645]" },
                          { label: "Costs", value: `$${btResult.metrics.total_costs.toFixed(2)}`, cls: "text-[#D1D4DC]" },
                          { label: "Trades", value: String(btResult.metrics.total_trades), cls: "text-[#D1D4DC]" },
                        ].map((m) => (
                          <div key={m.label} className="bg-[#131722] px-3 py-2">
                            <div className="text-[10px] uppercase tracking-wider text-[#787B86]">{m.label}</div>
                            <div className={cn("mt-0.5 font-mono text-[13px] font-semibold tabular-nums", m.cls)}>{m.value}</div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p className="text-[11px] text-[#787B86]">
                        Run a real Phase 2 event-driven backtest on {activePane.symbol} directly from the chart.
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
                        <div key={`${ev.timestamp}-${i}`} className="flex items-center justify-between gap-3 border-b border-[#2A2E39]/60 py-1">
                          <div className="flex min-w-0 items-center gap-2">
                            <span className="shrink-0 rounded bg-[#1E222D] px-1.5 py-px text-[10px] text-[#B2B5BE]">{ev.category}</span>
                            <span className="truncate text-[#D1D4DC]">{ev.action}</span>
                          </div>
                          <span className="shrink-0 text-[10px] text-[#787B86]">{fmtTimestamp(ev.timestamp)}</span>
                        </div>
                      ))
                    )}
                  </div>
                )}

                {bottomTab === "levels" && (
                  <div className="space-y-1 font-mono text-[11px]">
                    {activePane.levels.length === 0 ? (
                      <p className="text-[#787B86]">
                        Press <kbd className="rounded border border-[#363A45] bg-[#131722] px-1 text-[10px] text-[#F0F3FA]">H</kbd> or select the horizontal line tool and click on the chart to pin price levels.
                      </p>
                    ) : (
                      activePane.levels.map((lvl) => (
                        <div key={lvl.id} className="flex items-center justify-between rounded border border-[#2A2E39] bg-[#131722] px-3 py-1.5">
                          <span className="tabular-nums text-[#F0F3FA]">{activePane.symbol} · {fmtPrice(lvl.price)}</span>
                          <button
                            type="button"
                            onClick={() => updateActivePane((p) => ({ ...p, levels: p.levels.filter((x) => x.id !== lvl.id) }))}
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

        {/* Drag-resize handle for Right Dock */}
        {dockOpen && (
          <div
            role="separator"
            aria-orientation="vertical"
            aria-label="Resize side panel"
            onMouseDown={startDockResize}
            className="w-1 shrink-0 cursor-col-resize bg-[#2A2E39] hover:bg-[#2962FF]"
          />
        )}

        {/* Right Dock */}
        {dockOpen && (
          <aside
            style={{ width: dockWidth }}
            className="flex shrink-0 flex-col bg-[#161A25]"
          >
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
                    <Search className="pointer-events-none absolute left-2 top-1/2 h-3 w-3 -translate-y-1/2 text-[#787B86]" aria-hidden="true" />
                    <input
                      type="text"
                      value={wlFilter}
                      onChange={(e) => setWlFilter(e.target.value)}
                      placeholder="Filter symbols…"
                      aria-label="Filter watchlist"
                      className="h-7 w-full rounded border border-[#2A2E39] bg-[#131722] pl-7 pr-2 font-mono text-[11px] text-[#F0F3FA] placeholder-[#787B86]"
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

                <div className="grid grid-cols-[1fr_54px_62px_54px] items-center gap-1 border-b border-[#2A2E39] bg-[#131722] px-2.5 py-1.5 font-mono text-[9px] uppercase tracking-wider text-[#787B86]">
                  <button type="button" onClick={() => toggleSort("symbol")} className="flex items-center gap-0.5 text-left hover:text-[#D1D4DC]">
                    Symbol
                    <ArrowUpDown className="h-2.5 w-2.5" aria-hidden="true" />
                  </button>
                  <span className="text-center">Trend</span>
                  <button type="button" onClick={() => toggleSort("last")} className="text-right hover:text-[#D1D4DC]">Last</button>
                  <button type="button" onClick={() => toggleSort("change_pct")} className="text-right hover:text-[#D1D4DC]">Chg%</button>
                </div>

                <div className="min-h-0 flex-1 overflow-y-auto divide-y divide-[#2A2E39]/50">
                  {filteredWatchlist.map((item) => {
                    const active = item.symbol === activePane.symbol;
                    const up = item.change_pct >= 0;
                    return (
                      <button
                        key={item.symbol}
                        type="button"
                        onClick={() => selectSymbol(item.symbol)}
                        className={cn(
                          "hx-row grid w-full grid-cols-[1fr_54px_62px_54px] items-center gap-1 px-2.5 py-2 text-left",
                          active ? "bg-[#1E222D] text-[#F0F3FA]" : "hover:bg-[#1E222D]/60"
                        )}
                      >
                        <div className="min-w-0">
                          <div className="flex items-center gap-1">
                            {active && <span className="h-3 w-[2px] rounded bg-[#2962FF]" aria-hidden="true" />}
                            <span className="font-mono text-[11px] font-semibold text-[#F0F3FA]">{item.symbol}</span>
                          </div>
                          <div className="truncate text-[10px] text-[#787B86]">{item.name}</div>
                        </div>
                        <Sparkline values={item.sparkline} positive={up} width={50} height={18} />
                        <div className="text-right font-mono text-[11px] tabular-nums text-[#D1D4DC]">{fmtPrice(item.last)}</div>
                        <div className={cn("text-right font-mono text-[11px] tabular-nums", up ? "text-[#089981]" : "text-[#F23645]")}>
                          {fmtSignedPct(item.change_pct)}
                        </div>
                      </button>
                    );
                  })}
                </div>

                {/* Selected Symbol Detail Card */}
                {(() => {
                  const selectedItem = watchlist.find((w) => w.symbol === activePane.symbol);
                  if (!selectedItem) return null;
                  const up = selectedItem.change_pct >= 0;
                  const span = selectedItem.high - selectedItem.low;
                  const rangePct = span > 0 ? Math.max(0, Math.min(100, ((selectedItem.last - selectedItem.low) / span) * 100)) : 50;
                  return (
                    <div className="shrink-0 border-t border-[#2A2E39] bg-[#131722] p-3">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5">
                            <span className="font-mono text-[13px] font-semibold text-[#F0F3FA]">{selectedItem.symbol}</span>
                            <span className="rounded border border-[#2A2E39] bg-[#161A25] px-1 py-px font-mono text-[9px] text-[#787B86]">{selectedItem.asset_class}</span>
                          </div>
                          <div className="truncate text-[10px] text-[#787B86]">{selectedItem.name}</div>
                        </div>
                        <div className="shrink-0 text-right font-mono tabular-nums">
                          <div className="text-[13px] font-semibold text-[#F0F3FA]">{fmtPrice(selectedItem.last)}</div>
                          <div className={cn("text-[10px]", up ? "text-[#089981]" : "text-[#F23645]")}>
                            {up ? "+" : "−"}{fmtPrice(Math.abs(selectedItem.change))} ({fmtSignedPct(selectedItem.change_pct)})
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
                          <div className="absolute top-1/2 h-2.5 w-1 -translate-x-1/2 -translate-y-1/2 rounded-sm bg-[#F0F3FA]" style={{ left: `${rangePct}%` }} />
                        </div>
                      </div>
                      <div className="mt-2.5 grid grid-cols-3 gap-2 border-t border-[#2A2E39]/70 pt-2 font-mono text-[10px] tabular-nums">
                        <div>
                          <div className="text-[9px] text-[#787B86]">VOL</div>
                          <div className="text-[#D1D4DC]">{fmtVolume(selectedItem.volume)}</div>
                        </div>
                        <div>
                          <div className="text-[9px] text-[#787B86]">RVOL</div>
                          <div className={selectedItem.rvol >= 1.5 ? "text-[#D97706]" : "text-[#D1D4DC]"}>{selectedItem.rvol.toFixed(2)}×</div>
                        </div>
                        <div className="text-right">
                          <div className="text-[9px] text-[#787B86]">RSI 14</div>
                          <div className={selectedItem.rsi14 >= 70 ? "text-[#F23645]" : selectedItem.rsi14 <= 30 ? "text-[#089981]" : "text-[#D1D4DC]"}>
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
                  <div className="font-medium text-[#F0F3FA]">Research Assistant · {activePane.symbol}</div>
                  <div className="mt-0.5 text-[10px] text-[#787B86]">
                    Analysts propose hypotheses &amp; features only — never orders.
                  </div>
                </div>
                <div className="min-h-0 flex-1 space-y-2 overflow-y-auto p-3 text-[11px]">
                  {aiMessages.length === 0 ? (
                    <div className="space-y-2 text-[#787B86]">
                      <p className="leading-relaxed">
                        Ask for falsifiable research ideas on <span className="font-mono text-[#D1D4DC]">{activePane.symbol}</span> ({activePane.timeframe}).
                      </p>
                      {[
                        `Test a vol-scaled trend filter on ${activePane.symbol}`,
                        "Compare RSI(2) mean reversion vs buy-and-hold",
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
                      <div key={i} className={cn("rounded px-2.5 py-2 leading-relaxed", m.role === "user" ? "bg-[#1E222D] text-[#F0F3FA]" : "border border-[#2A2E39] bg-[#131722] text-[#D1D4DC]")}>
                        <div className="mb-0.5 font-mono text-[9px] uppercase text-[#787B86]">{m.role === "user" ? "You" : "Analyst"}</div>
                        {m.text}
                      </div>
                    ))
                  )}
                </div>
                <form onSubmit={handleAskAi} className="flex gap-1.5 border-t border-[#2A2E39] p-2">
                  <input
                    value={aiQuestion}
                    onChange={(e) => setAiQuestion(e.target.value)}
                    placeholder={`Ask about ${activePane.symbol}…`}
                    className="h-8 min-w-0 flex-1 rounded border border-[#2A2E39] bg-[#131722] px-2.5 text-[11px] text-[#F0F3FA] placeholder-[#787B86]"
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
                  Deterministic Telemetry · {activePane.symbol}
                </div>
                {telemetry ? (
                  <div className="divide-y divide-[#2A2E39] font-mono text-[11px] tabular-nums">
                    {[
                      { k: "Trend vs SMA 20", v: telemetry.sma20 ? (telemetry.last.close >= telemetry.sma20 ? "ABOVE" : "BELOW") : "—", cls: telemetry.sma20 && telemetry.last.close >= telemetry.sma20 ? "text-[#089981]" : "text-[#F23645]" },
                      { k: "Trend vs EMA 50", v: telemetry.ema50 ? (telemetry.last.close >= telemetry.ema50 ? "ABOVE" : "BELOW") : "—", cls: telemetry.ema50 && telemetry.last.close >= telemetry.ema50 ? "text-[#089981]" : "text-[#F23645]" },
                      { k: "RSI (14)", v: telemetry.rsi14.toFixed(1), cls: telemetry.rsi14 >= 70 ? "text-[#F23645]" : telemetry.rsi14 <= 30 ? "text-[#089981]" : "text-[#F0F3FA]" },
                      { k: "MACD (12, 26)", v: telemetry.macdLast !== undefined ? telemetry.macdLast.toFixed(2) : "—", cls: telemetry.macdLast !== undefined && telemetry.macdLast >= 0 ? "text-[#089981]" : "text-[#F23645]" },
                      { k: "MACD Histogram", v: telemetry.histLast !== undefined ? telemetry.histLast.toFixed(2) : "—", cls: telemetry.histLast !== undefined && telemetry.histLast >= 0 ? "text-[#089981]" : "text-[#F23645]" },
                      { k: "ATR (14)", v: telemetry.atrObj ? `${fmtPrice(telemetry.atrObj.atr)} (${telemetry.atrObj.atrPct.toFixed(2)}%)` : "—", cls: "text-[#D1D4DC]" },
                      { k: "Bollinger %B", v: `${telemetry.bbPos.toFixed(1)}%`, cls: "text-[#F0F3FA]" },
                      { k: "20-Bar Ann. Vol", v: `${(telemetry.annVol * 100).toFixed(1)}%`, cls: "text-[#F0F3FA]" },
                      { k: "Rel. Volume (RVOL)", v: `${telemetry.rvol.toFixed(2)}×`, cls: telemetry.rvol >= 1.5 ? "text-[#D97706]" : "text-[#D1D4DC]" },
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
