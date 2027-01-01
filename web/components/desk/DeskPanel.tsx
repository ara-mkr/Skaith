"use client";

import { useMemo } from "react";
import { TimeChart } from "@/components/charts";
import { FirstRun } from "@/components/desk/FirstRun";
import { SpaceTable } from "@/components/SpaceTable";
import { useCurve } from "@/components/useCurve";
import { Button, DataTable, ErrorNote, Loading, type DataColumn } from "@/components/ui";
import type { Fill, Overview, SpaceEvent } from "@/lib/api";
import { run } from "@/lib/commands";
import { cn, held, moment, money, moneyChange, pct, pctChange, price, tone, veiled } from "@/lib/format";
import type { Loaded } from "@/lib/hooks";
import { useLayout } from "@/lib/layout";

const wide = "hidden @3xl:table-cell";
type Owned = Overview["allocations"][number];

const sentence = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

function Holdings({ data, onPick }: { data: Overview; onPick: (symbol: string) => void }) {
  const rows: Owned[] = [...data.allocations, { symbol: "Cash", value: data.cash, weight: data.equity ? data.cash / data.equity : 0 }];
  const by = (symbol: string) =>
    data.space_rows
      .filter((s) => s.holdings.some((h) => h.symbol === symbol))
      .map((s) => s.name)
      .join(", ");
  const columns: DataColumn<Owned>[] = [
    {
      id: "symbol",
      label: "Symbol",
      by: (r) => r.symbol,
      look: "font-medium",
      cell: (r) => (r.symbol === "Cash" ? <span className="text-soft">Cash</span> : <button type="button" onClick={() => onPick(r.symbol)}>{r.symbol}</button>),
    },
    { id: "value", label: "Value", number: true, by: (r) => r.value, cell: (r) => money(r.value, 2) },
    { id: "share", label: "Share", number: true, by: (r) => r.weight, cell: (r) => pct(r.weight) },
    { id: "held", label: "Held by", className: cn(wide, "w-full"), look: "max-w-0 truncate text-soft", tip: (r) => by(r.symbol), cell: (r) => by(r.symbol) },
  ];
  return <DataTable name="desk.holdings" rows={rows} columns={columns} rowKey={(r) => r.symbol} title={(r) => r.symbol} onOpen={(r) => r.symbol !== "Cash" && onPick(r.symbol)} />;
}

function Trades({ data, onPick }: { data: Overview; onPick: (symbol: string) => void }) {
  if (!data.recent_fills.length) return <p className="px-4 py-3 text-muted">No trades yet.</p>;
  const columns: DataColumn<Fill>[] = [
    { id: "at", label: "Time", by: (f) => f.filled_at, look: "whitespace-nowrap text-muted", cell: (f) => moment(f.filled_at) },
    { id: "side", label: "Side", by: (f) => f.side, cell: (f) => <span className={f.side === "buy" ? "text-up" : "text-down"}>{f.side === "buy" ? "Buy" : "Sell"}</span> },
    { id: "symbol", label: "Symbol", by: (f) => f.symbol, look: "font-medium", cell: (f) => <button type="button" onClick={() => onPick(f.symbol)}>{f.symbol}</button> },
    { id: "amount", label: "Amount", number: true, by: (f) => f.quantity, cell: (f) => held(f.quantity.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })) },
    { id: "price", label: "Price", number: true, by: (f) => f.price, cell: (f) => price(f.price) },
    { id: "value", label: "Value", number: true, by: (f) => f.price * f.quantity, cell: (f) => money(f.price * f.quantity, 2) },
    { id: "space", label: "Strategy", by: (f) => f.space ?? "", className: wide, look: "whitespace-nowrap text-soft", cell: (f) => f.space },
    { id: "why", label: "Why", className: cn(wide, "w-full"), look: "max-w-0 truncate text-soft", tip: (f) => sentence(f.reason), cell: (f) => sentence(f.reason) },
  ];
  return <DataTable name="desk.trades" rows={data.recent_fills} columns={columns} rowKey={(f) => f.id} title={(f) => f.symbol} onOpen={(f) => onPick(f.symbol)} />;
}

function Log({ events }: { events: SpaceEvent[] }) {
  if (!events.length) return <p className="px-4 py-3 text-muted">Nothing has happened yet.</p>;
  return (
    <ul>
      {events.map((e, i) => (
        <li key={i} className="flex min-h-(--row) items-baseline gap-4 border-b border-line px-4 py-1 last:border-0">
          <span className="w-28 shrink-0 text-muted">{moment(e.at)}</span>
          <span className="w-44 shrink-0 truncate text-soft">{e.space}</span>
          <span className={e.kind === "halt" ? "text-down" : e.kind === "warning" ? "text-warn" : ""}>{veiled(e.text)}</span>
        </li>
      ))}
    </ul>
  );
}

function Total({ data }: { data: Overview }) {
  const { points, cursor, then, ranges } = useCurve(data.curve, "desk");
  const series = useMemo(
    () => [
      { key: "e", label: "Your strategies", color: "var(--strategy)", values: points.map((p) => p.equity) },
      { key: "b", label: "Same money in their benchmarks", color: "var(--muted)", values: points.map((p) => p.benchmark) },
    ],
    [points],
  );
  const since = data.capital ? data.total_pnl / data.capital : 0;
  return (
    <div className="flex h-full flex-col px-4 pt-3 pb-1">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <span className="text-section font-medium">{money(then ? then.equity : data.equity)}</span>
        {then ? (
          <span className="text-soft">
            {moment(then.at)}, benchmarks {money(then.benchmark)}
          </span>
        ) : (
          <span className={tone(data.total_pnl)}>
            {moneyChange(data.total_pnl)} ({pctChange(since, 2)}) <span className="text-muted">since the start</span>
          </span>
        )}
        <span className="ml-auto">{ranges}</span>
      </div>
      {points.length > 2 ? (
        <div className="mt-2 flex min-h-24 flex-1 flex-col">
          <TimeChart title="Value of all strategies" height="fill" names cursor={cursor} times={points.map((p) => p.at)} format={(v) => money(v, 0)} timeLabel={moment} series={series} />
        </div>
      ) : (
        <p className="mt-2 text-muted">The line starts after a few price checks.</p>
      )}
    </div>
  );
}

/** Everything about the account, under the chart. Picking a symbol here shows it above. */
export function DeskPanel({ overview, onPick }: { overview: Loaded<Overview>; onPick: (symbol: string) => void }) {
  const { data, error, reload } = overview;
  const [saved, setTab] = useLayout<string>("desk.tab", "strategies");
  if (!data) return <div className="p-4">{error ? <ErrorNote retry={reload}>{error}</ErrorNote> : <Loading label="Opening the desk" />}</div>;
  if (!data.spaces && !data.ai_spaces.length)
    return (
      <div className="min-h-0 flex-1 overflow-auto px-4 py-2">
        <FirstRun tested={data.recent_runs.length > 0} />
      </div>
    );
  const tabs = [
    { id: "strategies", label: "Strategies", count: data.space_rows.length + data.ai_spaces.length },
    { id: "holdings", label: "Holdings", count: data.allocations.length },
    { id: "trades", label: "Latest trades", count: 0 },
    { id: "total", label: "Total", count: 0 },
    { id: "log", label: "Log", count: 0 },
  ];
  const tab = tabs.find((t) => t.id === saved)?.id ?? "strategies";
  return (
    <>
      <div role="group" aria-label="Account" className="flex h-9 shrink-0 items-center gap-4 border-b border-line px-4">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            aria-pressed={t.id === tab}
            onClick={() => setTab(t.id)}
            className={cn("relative h-full shrink-0 font-medium", t.id === tab ? "text-ink after:absolute after:inset-x-0 after:bottom-0 after:h-0.5 after:bg-ink" : "text-muted hover:text-ink")}
          >
            {t.label}
            {t.count > 0 && <span className="ml-1.5 text-meta text-muted">{t.count}</span>}
          </button>
        ))}
        <Button small look="quiet" className="ml-auto" onClick={() => run("new-space")}>
          New AI space…
        </Button>
      </div>
      <div className="@container min-h-0 flex-1 overflow-auto">
        {tab === "strategies" ? (
          <SpaceTable rows={data.space_rows} aiRows={data.ai_spaces} />
        ) : tab === "holdings" ? (
          <Holdings data={data} onPick={onPick} />
        ) : tab === "trades" ? (
          <Trades data={data} onPick={onPick} />
        ) : tab === "total" ? (
          <Total data={data} />
        ) : (
          <Log events={data.recent_events} />
        )}
      </div>
    </>
  );
}
