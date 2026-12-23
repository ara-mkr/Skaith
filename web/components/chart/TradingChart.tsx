"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChevronDown, Columns2, Download, Minus, Square, Trash2 } from "lucide-react";
import {
  ChartPane,
  type ChartFill,
  type ChartPaneHandle,
  type ChartStyle,
  type IndicatorState,
  type UserLevel,
} from "@/components/chart/ChartPane";
import { Button, Page, Select, Tabs, buttonClass } from "@/components/ui";
import type { Overview, SpaceDetail, Timeframe, WatchRow } from "@/lib/api";
import { api } from "@/lib/api";
import { cn, pctChange, price, tone } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { typing } from "@/lib/shortcuts";
import { barsToCsv } from "@/lib/indicators";

const FRAMES: Timeframe[] = ["5m", "15m", "1h", "4h", "1D", "1W"];
const RANGES: [string, number | null][] = [
  ["3M", 66],
  ["1Y", 252],
  ["3Y", 756],
  ["All", null],
];
const INDICATORS: [keyof IndicatorState, string][] = [
  ["sma20", "20-day average"],
  ["ema50", "50-day exponential average"],
  ["ema200", "200-day exponential average"],
  ["bb", "Bollinger bands"],
  ["vwap", "VWAP, 20 bars"],
  ["rsi", "RSI"],
  ["macd", "MACD"],
];
const NONE: IndicatorState = { sma20: false, ema50: true, ema200: true, bb: false, vwap: false, rsi: false, macd: false };

interface Pane {
  symbol: string;
  timeframe: Timeframe;
  style: ChartStyle;
  indicators: IndicatorState;
  compare: string | null;
  levels: UserLevel[];
}
const newPane = (symbol: string): Pane => ({ symbol, timeframe: "1D", style: "candles", indicators: { ...NONE }, compare: null, levels: [] });

/** Every fill the user's spaces made in one symbol, shaped for chart markers. */
function useFills(symbol: string): ChartFill[] {
  const { data } = useApi<Overview>("/overview", 60_000);
  const [fills, setFills] = useState<ChartFill[]>([]);
  const ids = useMemo(() => (data?.space_rows ?? []).filter((s) => s.universe.includes(symbol)).map((s) => s.id).join(), [data, symbol]);
  useEffect(() => {
    let live = true;
    setFills([]);
    if (!ids) return;
    Promise.all(ids.split(",").map((id) => api<SpaceDetail>(`/spaces/${id}`)))
      .then((spaces) => {
        if (!live) return;
        setFills(
          spaces
            .flatMap((s) => s.fills.filter((f) => f.symbol === symbol).map((f) => ({ time: Math.floor(Date.parse(f.filled_at) / 1000), side: f.side, label: s.name })))
            .sort((a, b) => a.time - b.time),
        );
      })
      .catch(() => {});
    return () => {
      live = false;
    };
  }, [ids, symbol]);
  return fills;
}

function PaneView({ pane, active, ring, onActivate, onPatch, drawing, log, handle }: { pane: Pane; active: boolean; ring: boolean; onActivate: () => void; onPatch: (p: Partial<Pane>) => void; drawing: boolean; log: boolean; handle: (h: ChartPaneHandle | null) => void }) {
  const fills = useFills(pane.symbol);
  return (
    <ChartPane
      ref={handle}
      paneId={pane.symbol}
      symbol={pane.symbol}
      timeframe={pane.timeframe}
      count={5000}
      chartStyle={pane.style}
      indicators={pane.indicators}
      compareSymbol={pane.compare}
      logScale={log}
      magnet={false}
      toolMode={drawing && active ? "hline" : "crosshair"}
      levels={pane.levels}
      fills={fills}
      active={active}
      showActiveRing={ring}
      onActivate={onActivate}
      onAddLevel={(p) => onPatch({ levels: [...pane.levels, { id: `${Date.now()}`, price: p }] })}
      onToggleIndicator={(k) => onPatch({ indicators: { ...pane.indicators, [k]: !pane.indicators[k] } })}
      onClearCompare={() => onPatch({ compare: null })}
    />
  );
}

export function TradingChart() {
  const wanted = useSearchParams().get("symbol");
  const [panes, setPanes] = useState<Pane[]>(() => [newPane((wanted ?? "SPY").toUpperCase())]);
  const [active, setActive] = useState(0);
  const [draft, setDraft] = useState("");
  const [drawing, setDrawing] = useState(false);
  const [log, setLog] = useState(false);
  const handles = useRef<(ChartPaneHandle | null)[]>([]);
  const symbol = useRef<HTMLInputElement>(null);
  const watch = useApi<{ items: WatchRow[] }>("/watchlist", 60_000);
  const pane = panes[Math.min(active, panes.length - 1)];

  const patch = useCallback((i: number, p: Partial<Pane>) => setPanes((all) => all.map((x, k) => (k === i ? { ...x, ...p } : x))), []);
  const show = useCallback((symbol: string) => patch(active, { symbol, levels: [] }), [active, patch]);

  useEffect(() => {
    if (wanted) setPanes((all) => all.map((x, k) => (k === 0 ? { ...x, symbol: wanted.toUpperCase(), levels: [] } : x)));
  }, [wanted]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setDrawing(false);
      if (e.metaKey || e.ctrlKey || e.altKey || typing(e.target) || document.querySelector("dialog[open]")) return;
      const frame = FRAMES[Number(e.key) - 1];
      if (e.key === "/") symbol.current?.focus();
      else if (frame) patch(active, { timeframe: frame });
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [active, patch]);

  function download() {
    const bars = handles.current[active]?.getBars() ?? [];
    if (!bars.length) return;
    const url = URL.createObjectURL(new Blob([barsToCsv(pane.symbol, pane.timeframe, bars)], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `${pane.symbol.replace("/", "-")}-${pane.timeframe}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  const watchlist = (
    <div className="type-narrow">
            {watch.error && <p className="p-3 text-down">{watch.error}</p>}
            {watch.data?.items.map((w) => (
              <button
                key={w.symbol}
                type="button"
                data-row
                onClick={() => show(w.symbol)}
                className={cn("flex w-full items-center gap-3 border-b border-line px-4 py-1.5 text-left hover:bg-raised", w.symbol === pane.symbol && "bg-raised")}
              >
                <span className="min-w-0 flex-1">
                  <span className="block font-semibold">{w.symbol}</span>
                  <span className="block truncate text-meta text-muted" title={w.name}>{w.name}</span>
                </span>
                {w.available && w.last !== undefined ? (
                  <>
                    <span className="text-right">
                      <span className="block">{price(w.last)}</span>
                      <span className={cn("block text-meta", tone(w.change_pct ?? 0))}>{pctChange((w.change_pct ?? 0) / 100, 2)}</span>
                    </span>
                  </>
                ) : (
                  <span className="text-meta text-muted">No price</span>
                )}
              </button>
            ))}
    </div>
  );

  return (
    <Page title={`${pane.symbol} chart`} flush inspector={watchlist} inspectorLabel="Watchlist">
    <div className="flex h-full flex-col">
      <div className="flex min-h-11 shrink-0 flex-wrap items-center gap-2 border-b border-line px-3 py-2">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (draft.trim()) show(draft.trim().toUpperCase());
            setDraft("");
          }}
        >
          <input
            ref={symbol}
            autoComplete="off"
            autoCorrect="off"
            spellCheck={false}
            title="Symbol  /"
            value={draft}
            onChange={(e) => setDraft(e.target.value.toUpperCase())}
            placeholder={pane.symbol}
            aria-label="Symbol"
            className="h-7 w-24 rounded-md border border-line-strong bg-ground px-2.5 font-semibold placeholder:text-ink focus:border-ink focus:outline-none"
          />
        </form>
        <Tabs label="Bar size" value={pane.timeframe} onChange={(timeframe) => patch(active, { timeframe })} options={FRAMES.map((f) => ({ id: f, label: f }))} />
        <Tabs
          label="Chart style"
          value={pane.style}
          onChange={(style) => patch(active, { style })}
          options={[
            { id: "candles", label: "Candles" },
            { id: "line", label: "Line" },
          ]}
        />
        <details className="relative">
          <summary className="flex h-7 list-none items-center gap-1 rounded-md border border-line-strong px-2.5 text-body font-medium hover:bg-raised">
            Indicators <ChevronDown className="size-3.5" aria-hidden />
          </summary>
          <div className="absolute top-9 left-0 z-40 w-64 rounded-lg border border-line-strong bg-overlay p-1 shadow-[0_8px_24px_rgb(0_0_0/0.45)]">
            {INDICATORS.map(([k, label]) => (
              <label key={k} className="flex items-center gap-2.5 rounded px-2 py-1 hover:bg-line-strong">
                <input
                  type="checkbox"
                  className="size-4 accent-(--ink)"
                  checked={pane.indicators[k]}
                  onChange={(e) => patch(active, { indicators: { ...pane.indicators, ...(k === "rsi" ? { macd: false } : k === "macd" ? { rsi: false } : {}), [k]: e.target.checked } })}
                />
                {label}
              </label>
            ))}
          </div>
        </details>
        <Select
          label="Compare with"
          className="h-7 w-36"
          value={pane.compare ?? ""}
          onChange={(compare) => patch(active, { compare: compare || null })}
          options={[{ id: "", label: "No comparison" }, ...["SPY", "QQQ", "TLT", "GLD", "BTC/USD"].filter((s) => s !== pane.symbol).map((s) => ({ id: s, label: s }))]}
        />
        <Link href={`/trade?symbol=${encodeURIComponent(pane.symbol)}`} className={buttonClass("plain", true)}>
          Trade it by hand
        </Link>
        <div className="ml-auto flex items-center gap-1">
          <Button small look="quiet" aria-pressed={drawing} title="Draw a price line" aria-label="Draw a price line" onClick={() => setDrawing(!drawing)} className={drawing ? "bg-raised text-ink" : ""}>
            <Minus className="size-4" />
          </Button>
          {pane.levels.length > 0 && (
            <Button small look="quiet" title="Remove price lines" aria-label="Remove price lines" onClick={() => patch(active, { levels: [] })}>
              <Trash2 className="size-4" />
            </Button>
          )}
          <Button small look="quiet" title="Download as CSV" aria-label="Download as CSV" onClick={download}>
            <Download className="size-4" />
          </Button>
          <Button
            small
            look="quiet"
            title={panes.length === 1 ? "Two charts" : "One chart"}
            aria-label={panes.length === 1 ? "Show two charts" : "Show one chart"}
            onClick={() => {
              setPanes((all) => (all.length === 1 ? [...all, newPane(all[0].symbol === "SPY" ? "QQQ" : "SPY")] : [all[active] ?? all[0]]));
              setActive(0);
            }}
          >
            {panes.length === 1 ? <Columns2 className="size-4" /> : <Square className="size-4" />}
          </Button>
        </div>
      </div>
      <div className="flex min-h-0 flex-1">
        <div className="flex min-w-0 flex-1 gap-px bg-line">
          {panes.map((p, i) => (
            <PaneView
              key={i}
              pane={p}
              active={i === active}
              ring={panes.length > 1}
              onActivate={() => setActive(i)}
              onPatch={(x) => patch(i, x)}
              drawing={drawing}
              log={log}
              handle={(h) => {
                handles.current[i] = h;
              }}
            />
          ))}
        </div>
      </div>
      <div className="flex h-8 shrink-0 items-center gap-1 border-t border-line px-2">
          {RANGES.map(([label, n]) => (
            <Button key={label} small look="quiet" onClick={() => handles.current[active]?.applyRange(n)}>
              {label}
            </Button>
          ))}
          <Button small look="quiet" aria-pressed={log} onClick={() => setLog(!log)} className={log ? "bg-raised text-ink" : ""}>
            Log
          </Button>
      <p className="ml-auto truncate px-1 text-meta text-muted">
        Prices from Yahoo Finance and Kraken. Charts by{" "}
        <a href="https://www.tradingview.com/" target="_blank" rel="noreferrer" className="underline underline-offset-2 hover:text-ink">
          TradingView Lightweight Charts
        </a>
        .
      </p>
      </div>
    </div>
    </Page>
  );
}
