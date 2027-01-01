"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Columns2, Download, PanelRight, Trash2 } from "lucide-react";
import {
  ChartPane,
  type ChartFill,
  type ChartPaneHandle,
  type ChartStyle,
  type IndicatorState,
  type UserLevel,
} from "@/components/chart/ChartPane";
import { SymbolSearch } from "@/components/chart/SymbolSearch";
import { Watchlist } from "@/components/chart/Watchlist";
import { DeskPanel } from "@/components/desk/DeskPanel";
import { Button, Menu, Page, Tabs, buttonClass, showMenu } from "@/components/ui";
import type { Overview, SpaceDetail, Timeframe, WatchRow } from "@/lib/api";
import { api } from "@/lib/api";
import { run } from "@/lib/commands";
import { cn, pctChange, price, tone } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useLayout } from "@/lib/layout";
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
const STYLES: Record<ChartStyle, string> = { candles: "Candles", line: "Line", area: "Area" };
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
function useFills(symbol: string, data: Overview | null): ChartFill[] {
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

function PaneView({ pane, data, active, ring, onActivate, onPatch, onMenu, onDrawn, drawing, magnet, log, handle }: { pane: Pane; data: Overview | null; active: boolean; ring: boolean; onActivate: () => void; onPatch: (p: Partial<Pane>) => void; onMenu: (e: React.MouseEvent<HTMLElement>, price: number | null) => void; onDrawn: () => void; drawing: boolean; magnet: boolean; log: boolean; handle: (h: ChartPaneHandle | null) => void }) {
  const fills = useFills(pane.symbol, data);
  return (
    <ChartPane
      ref={handle}
      paneId={pane.symbol}
      symbol={pane.symbol}
      timeframe={pane.timeframe}
      count={5000}
      firstBars={130}
      chartStyle={pane.style}
      indicators={pane.indicators}
      compareSymbol={pane.compare}
      logScale={log}
      magnet={magnet}
      toolMode={drawing && active ? "hline" : "crosshair"}
      levels={pane.levels}
      fills={fills}
      active={active}
      showActiveRing={ring}
      onActivate={onActivate}
      onMenu={onMenu}
      onAddLevel={(p) => {
        onPatch({ levels: [...pane.levels, { id: `${Date.now()}`, price: p }] });
        onDrawn();
      }}
      onToggleIndicator={(k) => onPatch({ indicators: { ...pane.indicators, [k]: !pane.indicators[k] } })}
      onClearCompare={() => onPatch({ compare: null })}
    />
  );
}

/** A tool in one of the chart's bars. It stays lit while it is on. */
function Tool({ label, on, onClick, children }: { label: string; on?: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      aria-pressed={on}
      onClick={onClick}
      className={cn("flex size-7 shrink-0 items-center justify-center rounded-md hover:bg-raised hover:text-ink", on ? "bg-raised text-ink" : "text-muted")}
    >
      {children}
    </button>
  );
}

/** Drawn on a 16px grid with square ends. */
const Shape = ({ d }: { d: string }) => (
  <svg viewBox="0 0 16 16" className="size-4" fill="none" stroke="currentColor" strokeWidth={1.5} aria-hidden>
    <path d={d} />
  </svg>
);

export function TradingChart() {
  const params = useSearchParams();
  const wanted = params.get("symbol");
  const against = params.get("compare")?.toUpperCase() ?? null;
  const [panes, setPanes] = useState<Pane[]>(() => [{ ...newPane((wanted ?? "SPY").toUpperCase()), compare: against }]);
  const [active, setActive] = useState(0);
  const [drawing, setDrawing] = useState(false);
  const [log, setLog] = useLayout<boolean>("chart.log", false);
  const [magnet, setMagnet] = useLayout<boolean>("chart.magnet", false);
  const handles = useRef<(ChartPaneHandle | null)[]>([]);
  const watch = useApi<{ items: WatchRow[] }>("/watchlist", 60_000);
  const overview = useApi<Overview>("/overview", 15_000);
  const pane = panes[Math.min(active, panes.length - 1)];

  const patch = useCallback((i: number, p: Partial<Pane>) => setPanes((all) => all.map((x, k) => (k === i ? { ...x, ...p } : x))), []);
  const show = useCallback((symbol: string) => patch(active, { symbol, levels: [] }), [active, patch]);

  useEffect(() => {
    if (wanted) setPanes((all) => all.map((x, k) => (k === 0 ? { ...x, symbol: wanted.toUpperCase(), levels: [], ...(against && { compare: against }) } : x)));
  }, [wanted, against]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setDrawing(false);
      if (e.metaKey || e.ctrlKey || e.altKey || typing(e.target) || document.querySelector("dialog[open]")) return;
      const frame = FRAMES[Number(e.key) - 1];
      if (e.key === "/") run("symbol-search");
      else if (frame) patch(active, { timeframe: frame });
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [active, patch]);

  function download(which = active) {
    const { symbol, timeframe } = panes[which] ?? pane;
    const bars = handles.current[which]?.getBars() ?? [];
    if (!bars.length) return;
    const url = URL.createObjectURL(new Blob([barsToCsv(symbol, timeframe, bars)], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `${symbol.replace("/", "-")}-${timeframe}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  const compares = [...new Set(["SPY", "QQQ", "TLT", "GLD", "BTC/USD", ...(watch.data?.items ?? []).map((w) => w.symbol)])].filter((s) => s !== pane.symbol);
  const two = panes.length > 1;
  const quote = watch.data?.items.find((w) => w.symbol === pane.symbol);

  return (
    <Page
      title={`${pane.symbol}${quote?.last !== undefined ? ` ${price(quote.last)}` : ""}`}
      name="desk"
      lowerSize={208}
      bare
      flush
      lower={<DeskPanel overview={overview} onPick={show} />}
      inspector={<Watchlist watch={watch} current={pane.symbol} onPick={show} />}
      inspectorLabel="Watchlist"
    >
      <div className="@container/chart flex h-full flex-col">
        <div role="toolbar" aria-label="Chart" className="flex h-10 shrink-0 items-center gap-1 border-b border-line px-2">
          <SymbolSearch symbol={pane.symbol} known={watch.data?.items ?? []} onPick={show} />
          {quote?.last !== undefined && (
            <span className="mr-3 flex items-baseline gap-2 @max-[760px]/chart:hidden">
              <span className={cn("text-section font-medium", tone(quote.change_pct ?? 0))}>{price(quote.last)}</span>
              <span className={tone(quote.change_pct ?? 0)}>{pctChange((quote.change_pct ?? 0) / 100, 2)}</span>
            </span>
          )}
          <Tabs label="Bar size, 1 to 6" value={pane.timeframe} onChange={(timeframe) => patch(active, { timeframe })} options={FRAMES.map((f) => ({ id: f, label: f }))} />
          <Menu
            label="Chart type"
            text={STYLES[pane.style]}
            items={(Object.keys(STYLES) as ChartStyle[]).map((style) => ({ label: STYLES[style], checked: style === pane.style, onSelect: () => patch(active, { style }) }))}
          />
          <Menu
            label="Indicators"
            text="Indicators"
            items={INDICATORS.map(([k, label]) => ({
              label,
              checked: pane.indicators[k],
              stay: true,
              // RSI and MACD share the space under the price, so one takes the place of the other.
              onSelect: () => patch(active, { indicators: { ...pane.indicators, ...(k === "rsi" ? { macd: false } : k === "macd" ? { rsi: false } : {}), [k]: !pane.indicators[k] } }),
            }))}
          />
          <Menu
            label="Compare with another symbol"
            text="Compare"
            items={[
              { label: "Nothing", checked: !pane.compare, onSelect: () => patch(active, { compare: null }) },
              ...compares.map((s) => ({ label: s, checked: s === pane.compare, onSelect: () => patch(active, { compare: s }) })),
            ]}
          />
          <div className="ml-auto flex items-center gap-1">
            <Tool label="Download as CSV" onClick={() => download()}>
              <Download className="size-4" aria-hidden />
            </Tool>
            <Tool
              label="Two charts side by side"
              on={two}
              onClick={() => {
                setPanes((all) => (all.length === 1 ? [...all, newPane(all[0].symbol === "SPY" ? "QQQ" : "SPY")] : [all[active] ?? all[0]]));
                setActive(0);
              }}
            >
              <Columns2 className="size-4" aria-hidden />
            </Tool>
            <Tool label="Show or hide the watchlist" onClick={() => run("inspector")}>
              <PanelRight className="size-4" aria-hidden />
            </Tool>
            <Link href={`/trade?symbol=${encodeURIComponent(pane.symbol)}`} className={cn(buttonClass("plain", true), "ml-1")}>
              Trade
            </Link>
          </div>
        </div>
        <div className="flex min-h-0 flex-1">
          <div role="toolbar" aria-label="Drawing" aria-orientation="vertical" className="flex w-10 shrink-0 flex-col items-center gap-1 border-r border-line py-1.5">
            <Tool label="Read values" on={!drawing} onClick={() => setDrawing(false)}>
              <Shape d="M8 1.5v13M1.5 8h13" />
            </Tool>
            <Tool label="Draw a price level" on={drawing} onClick={() => setDrawing(!drawing)}>
              <Shape d="M1.5 8H6M10 8h4.5M6 6h4v4H6z" />
            </Tool>
            <Tool label="Snap to the close" on={magnet} onClick={() => setMagnet(!magnet)}>
              <Shape d="M3 2v6a5 5 0 0 0 10 0V2M3 5h3M10 5h3M6 2v6a2 2 0 0 0 4 0V2" />
            </Tool>
            {pane.levels.length > 0 && (
              <Tool label="Remove the price levels" onClick={() => patch(active, { levels: [] })}>
                <Trash2 className="size-4" aria-hidden />
              </Tool>
            )}
          </div>
          <div className="flex min-w-0 flex-1 gap-px bg-line">
            {panes.map((p, i) => (
              <PaneView
                key={i}
                pane={p}
                data={overview.data}
                active={i === active}
                ring={two}
                onActivate={() => setActive(i)}
                onPatch={(x) => patch(i, x)}
                onMenu={(e, at) => {
                  setActive(i);
                  showMenu(e, `${p.symbol} chart`, [
                    at !== null && { label: `Add level at ${price(at)}`, onSelect: () => patch(i, { levels: [...p.levels, { id: `${Date.now()}`, price: at }] }) },
                    at !== null && { label: "Copy price", onSelect: () => void navigator.clipboard.writeText(String(at)) },
                    { label: "Reset view", onSelect: () => handles.current[i]?.applyRange(252) },
                    { label: "Export CSV", onSelect: () => download(i) },
                  ]);
                }}
                onDrawn={() => setDrawing(false)}
                drawing={drawing}
                magnet={magnet}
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
            <Button key={label} small look="quiet" title={n ? `The latest ${n} bars` : "The whole history"} onClick={() => handles.current[active]?.applyRange(n)}>
              {label}
            </Button>
          ))}
          <Button small look="quiet" aria-pressed={log} title="Equal steps for equal percentages" onClick={() => setLog(!log)} className={log ? "bg-raised text-ink" : ""}>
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
