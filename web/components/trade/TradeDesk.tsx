"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChartPane, type ChartFill, type IndicatorState } from "@/components/chart/ChartPane";
import type { PlanLine } from "@/components/chart/shapes";
import { CoachPanel } from "@/components/trade/CoachPanel";
import { EMPTY, TicketForm, toTicket, type Draft } from "@/components/trade/TicketForm";
import { TradeTabs } from "@/components/trade/TradeTabs";
import { VoiceBar } from "@/components/voice/VoiceBar";
import { Button, Dialog, ErrorNote, Field, Loading, Page, Tabs, inputClass } from "@/components/ui";
import { api, post, type CoachMessage, type CoachState, type Drawing, type HandAccount, type Timeframe } from "@/lib/api";
import { cn, money, moneyChange, pctChange, tone } from "@/lib/format";
import { useApi } from "@/lib/hooks";

const FRAMES: Timeframe[] = ["5m", "15m", "1h", "1D", "1W"];
const COMMON = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "GLD", "TLT", "BTC/USD", "ETH/USD", "SOL/USD"];
const PLAIN: IndicatorState = { sma20: false, ema50: false, ema200: false, bb: false, vwap: false, rsi: false, macd: false };
const nothing = () => {};

function Start({ onOpen, again, onClose }: { onOpen: (a: HandAccount) => void; again?: boolean; onClose?: () => void }) {
  const [capital, setCapital] = useState("10000");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const form = (
    <form
      className="space-y-4"
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        try {
          onOpen(await post<HandAccount>("/hand/open", { capital: Number(capital.replace(/[,$\s]/g, "")) }));
          onClose?.();
        } catch (err) {
          setError(err instanceof Error ? err.message : "Could not start");
          setBusy(false);
        }
      }}
    >
      <div className="max-w-60">
        <Field label="Practice money ($)">
          <input inputMode="decimal" className={inputClass} value={capital} onChange={(e) => setCapital(e.target.value)} />
        </Field>
      </div>
      <ErrorNote>{error}</ErrorNote>
      <Button type="submit" look="primary" busy={busy}>
        {again ? "Start again" : "Start trading"}
      </Button>
    </form>
  );
  if (again)
    return (
      <Dialog title="Start again?" onClose={onClose ?? nothing}>
        <p className="mb-4 text-soft">Your positions and history leave the screen and a new account begins. The old one is kept in a file on this computer.</p>
        {form}
      </Dialog>
    );
  return (
    <div className="mx-auto max-w-xl px-6 pt-[12vh]">
      <h2 className="type-wide text-figure font-semibold">You trade. The AI watches your back.</h2>
      <p className="mt-2 mb-6 text-soft">
        Buy and sell at real prices with practice money. You are warned before a risky order, told what went well and badly after each trade, and can have the
        important lines drawn on the chart. No real money is ever used here.
      </p>
      {form}
    </div>
  );
}

export function TradeDesk() {
  const wanted = useSearchParams().get("symbol");
  const [symbol, setSymbol] = useState((wanted ?? "SPY").toUpperCase());
  const [typed, setTyped] = useState("");
  const [frame, setFrame] = useState<Timeframe>("1D");
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [picking, setPicking] = useState<"stop" | "target" | null>(null);
  const [hidden, setHidden] = useState(false);
  const [restart, setRestart] = useState(false);
  const [fresh, setFresh] = useState<HandAccount | null>(null);
  const [askError, setAskError] = useState("");
  const hand = useApi<HandAccount | { started: false }>("/hand", 4_000);
  const quote = useApi<{ symbol: string; price: number; market_open: boolean }>(`/hand/quote?symbol=${encodeURIComponent(symbol)}`, 5_000);
  const [waiting, setWaiting] = useState(false);
  const talk = useApi<CoachState>("/hand/coach", waiting ? 1_000 : 6_000);
  const board = useApi<{ drawings: Drawing[] }>(`/hand/drawings?symbol=${encodeURIComponent(symbol)}`);
  const account = fresh ?? (hand.data?.started ? hand.data : null);

  useEffect(() => setFresh(null), [hand.data]);
  useEffect(() => {
    if (wanted) setSymbol(wanted.toUpperCase());
  }, [wanted]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setPicking(null);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const patch = useCallback((p: Partial<Draft>) => setDraft((d) => ({ ...d, ...p })), []);
  const show = useCallback((next: string) => {
    setSymbol(next);
    setDraft(EMPTY);
    setPicking(null);
  }, []);

  const price = quote.data?.price ?? null;
  const use = useCallback(
    (m: CoachMessage) => {
      if (!m.ticket) return;
      if (m.symbol !== symbol) setSymbol(m.symbol);
      setDraft({
        side: m.ticket.side,
        unit: "units",
        amount: m.ticket.quantity ? String(m.ticket.quantity) : "",
        stop: m.ticket.stop ? String(m.ticket.stop) : "",
        target: m.ticket.target ? String(m.ticket.target) : "",
        filledBy: m.by === "Rules" ? "Your coach" : m.by,
      });
    },
    [symbol],
  );

  // When an answer arrives, show what it drew and what it filled in. Old answers do nothing.
  const messages = talk.data?.messages;
  const known = useRef<Set<string> | null>(null);
  const reloadBoard = board.reload;
  useEffect(() => {
    if (!messages) return;
    setWaiting(messages.some((m) => m.status === "working"));
    const done = messages.filter((m) => m.role === "coach" && m.status !== "working");
    if (known.current === null) {
      known.current = new Set(done.map((m) => m.id));
      return;
    }
    for (const m of done) {
      if (known.current.has(m.id)) continue;
      known.current.add(m.id);
      void reloadBoard();
      if (m.drawings.length) setHidden(false);
      use(m);
    }
  }, [messages, reloadBoard, use]);

  const reloadTalk = talk.reload;
  const send = useCallback(
    async (text: string, spoken: boolean) => {
      const reply = await post<CoachMessage>("/hand/coach", { text, symbol, timeframe: frame, draft: toTicket(draft, symbol, price), spoken });
      await reloadTalk();
      return reply;
    },
    [symbol, frame, draft, price, reloadTalk],
  );
  const ask = useCallback(
    async (text: string) => {
      setAskError("");
      try {
        await send(text, false);
      } catch (e) {
        setAskError(e instanceof Error ? e.message : "Could not send that");
      }
    },
    [send],
  );
  const askAloud = useCallback(
    async (text: string) => {
      const { id } = await send(text, true);
      for (;;) {
        await new Promise((r) => setTimeout(r, 600));
        const now = await api<CoachState>("/hand/coach");
        const reply = now.messages.find((m) => m.id === id);
        if (reply?.status === "working") continue;
        await reloadTalk();
        return reply?.text ?? "";
      }
    },
    [send, reloadTalk],
  );

  const fills: ChartFill[] = useMemo(
    () =>
      (account?.fills ?? [])
        .filter((f) => f.symbol === symbol)
        .map((f) => ({ time: Math.floor(Date.parse(f.filled_at) / 1000), side: f.side, label: "" }))
        .reverse(),
    // Only a new fill may rebuild the chart; the account itself is refreshed every few seconds.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [account?.fills[0]?.id, account?.fills.length, symbol],
  );

  const held = account?.positions.find((p) => p.symbol === symbol);
  const planKey = JSON.stringify([held?.average_price, held?.stop, held?.target, draft.side === "buy" ? [draft.stop, draft.target] : []]);
  const plan: PlanLine[] = useMemo(() => {
    const [entry, stop, target, next] = JSON.parse(planKey) as [number | null, number | null, number | null, string[]];
    const lines: PlanLine[] = [];
    const add = (p: number | null | undefined, label: string, kind: PlanLine["tone"]) => {
      if (p && Number.isFinite(p) && p > 0) lines.push({ price: p, label, tone: kind });
    };
    add(entry, "Bought", "entry");
    add(stop, "Stop", "stop");
    add(target, "Target", "target");
    add(Number(next[0]), "New stop", "stop");
    add(Number(next[1]), "New target", "target");
    // A half-typed number would squash the chart, so keep only prices near the current one.
    return lines.filter((l) => !price || (l.price > price * 0.4 && l.price < price * 2.5));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [planKey]);

  if (!hand.data) return <Page title="Trade">{hand.error ? <ErrorNote retry={hand.reload}>{hand.error}</ErrorNote> : <Loading />}</Page>;
  if (!account) return <Page title="Trade"><Start onOpen={(a) => { setFresh(a); void hand.reload(); }} /></Page>;

  const drawings = board.data?.drawings ?? [];
  return (
    <Page title="Trade" flush fill>
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto lg:flex-row lg:overflow-hidden">
      <div className="flex min-h-[640px] min-w-0 flex-1 flex-col lg:min-h-0">
        <div className="flex flex-wrap items-center gap-2 border-b border-line px-3 py-2">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (typed.trim()) show(typed.trim().toUpperCase());
              setTyped("");
            }}
          >
            <input
              list="common-symbols"
              value={typed}
              onChange={(e) => setTyped(e.target.value.toUpperCase())}
              placeholder={symbol}
              aria-label="Symbol"
              className="h-7 w-28 rounded-md border border-line-strong bg-ground px-2.5 font-semibold placeholder:text-ink focus:border-ink focus:outline-none"
            />
            <datalist id="common-symbols">
              {COMMON.map((s) => (
                <option key={s} value={s} />
              ))}
            </datalist>
          </form>
          <Tabs label="Bar size" value={frame} onChange={setFrame} options={FRAMES.map((f) => ({ id: f, label: f }))} />
          <div className="ml-auto flex items-baseline gap-3 text-body">
            <span>
              <span className="font-semibold">{money(account.value, 2)}</span> <span className={tone(account.total_return)}>{pctChange(account.total_return, 2)}</span>
            </span>
            <span className={cn("hidden sm:inline", tone(account.day_pnl))}>{moneyChange(account.day_pnl)} today</span>
            <button type="button" onClick={() => setRestart(true)} className="text-muted underline underline-offset-2 hover:text-ink">
              Start again
            </button>
          </div>
        </div>
        <div className="flex min-h-0 flex-1">
          <ChartPane
            paneId="trade"
            symbol={symbol}
            timeframe={frame}
            count={1500}
            chartStyle="candles"
            indicators={PLAIN}
            compareSymbol={null}
            logScale={false}
            magnet={false}
            toolMode={picking ? "hline" : "crosshair"}
            pickHint={`Click the chart to set the ${picking}`}
            levels={NO_LEVELS}
            fills={fills}
            active
            showActiveRing={false}
            onActivate={nothing}
            onAddLevel={(p) => {
              if (picking) patch({ side: "buy", [picking]: String(p) });
              setPicking(null);
            }}
            onToggleIndicator={nothing}
            onClearCompare={nothing}
            drawings={hidden ? NO_DRAWINGS : drawings}
            plan={plan}
            livePrice={quote.data?.symbol === symbol ? quote.data.price : undefined}
            refreshMs={60_000}
            firstBars={130}
          />
        </div>
        <TradeTabs
          account={account}
          drawings={drawings}
          hidden={hidden}
          onHide={setHidden}
          onDrawings={() => void board.reload()}
          onAccount={setFresh}
          onShow={show}
          onSell={(p) => {
            setSymbol(p.symbol);
            setDraft({ ...EMPTY, side: "sell", unit: "units", amount: String(p.quantity) });
          }}
        />
        <p className="border-t border-line px-3 py-1 text-meta text-muted">
          Prices from Yahoo Finance and Kraken. Charts by{" "}
          <a href="https://www.tradingview.com/" target="_blank" rel="noreferrer" className="underline underline-offset-2 hover:text-ink">
            TradingView Lightweight Charts
          </a>
          .
        </p>
      </div>
      <aside className="flex w-full shrink-0 flex-col border-line lg:w-84 lg:overflow-y-auto lg:border-l">
        <TicketForm
          symbol={symbol}
          price={quote.data?.symbol === symbol ? price : null}
          marketOpen={quote.data?.market_open ?? true}
          account={account}
          draft={draft}
          onChange={patch}
          picking={picking}
          onPick={setPicking}
          onSent={setFresh}
          coachName={talk.data?.name ?? "your coach"}
          onAsk={(q) => void ask(q)}
        />
        <CoachPanel state={talk.data} error={askError || (quote.error && `${symbol}: ${quote.error}`)} onAsk={(t) => void ask(t)} onUse={use} voice={<VoiceBar name={talk.data?.name ?? "Coach"} ask={askAloud} />} />
      </aside>
      {restart && <Start again onOpen={(a) => { setFresh(a); void hand.reload(); }} onClose={() => setRestart(false)} />}
    </div>
    </Page>
  );
}

const NO_LEVELS: never[] = [];
const NO_DRAWINGS: Drawing[] = [];
