"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { TimeChart } from "@/components/charts";
import { FirstRun } from "@/components/desk/FirstRun";
import { Recent } from "@/components/desk/Recent";
import { SpaceTable } from "@/components/SpaceTable";
import { Block, ErrorNote, Loading, Page, Tabs } from "@/components/ui";
import type { Overview } from "@/lib/api";
import { moment, money, moneyChange, pct, pctChange, tone } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useLayout } from "@/lib/layout";

const DAY = 86_400_000;
const RANGES = [
  { id: "1D", label: "1D", days: 1 },
  { id: "1W", label: "1W", days: 7 },
  { id: "1M", label: "1M", days: 31 },
  { id: "all", label: "All", days: Infinity },
];

function Allocation({ data }: { data: Overview }) {
  const rows = [
    ...data.allocations.slice(0, 12).map((a) => ({ ...a, href: `/chart?symbol=${encodeURIComponent(a.symbol)}` })),
    { symbol: "Cash", value: data.cash, weight: data.equity ? data.cash / data.equity : 0, href: "" },
  ];
  return (
    <ul className="type-narrow space-y-1">
      {rows.map((a) => (
        <li key={a.symbol} className="grid grid-cols-[4.5rem_1fr_4rem_2.25rem] items-center gap-2">
          {a.href ? (
            <Link href={a.href} className="font-semibold hover:underline">
              {a.symbol}
            </Link>
          ) : (
            <span className="text-soft">{a.symbol}</span>
          )}
          <span className="h-1 bg-line">
            <span className={a.href ? "block h-1 bg-soft" : "block h-1 bg-line-strong"} style={{ width: `${Math.min(100, a.weight * 100)}%` }} />
          </span>
          <span className="text-right">{money(a.value, 0)}</span>
          <span className="text-right text-muted">{pct(a.weight, 0)}</span>
        </li>
      ))}
    </ul>
  );
}

export default function DeskPage() {
  const { data, error, reload } = useApi<Overview>("/overview", 15_000);
  const [saved, setRange] = useLayout<string>("desk.range", "all");
  const range = RANGES.find((r) => r.id === saved) ?? RANGES[3];
  const [at, setAt] = useState<number | null>(null);
  const points = useMemo(() => {
    const all = data?.curve ?? [];
    const from = Date.now() - range.days * DAY;
    const some = all.filter((p) => Date.parse(p.at) >= from);
    return some.length > 2 ? some : all;
  }, [data, range]);
  const series = useMemo(
    () => [
      { key: "e", label: "Your spaces", color: "var(--strategy)", values: points.map((p) => p.equity) },
      { key: "b", label: "Benchmarks", color: "var(--muted)", values: points.map((p) => p.benchmark) },
    ],
    [points],
  );

  if (!data) return <Page title="Desk">{error ? <ErrorNote retry={reload}>{error}</ErrorNote> : <Loading label="Opening the desk" shape="figure" />}</Page>;
  const halted = data.halted && (
    <div className="mb-4 shrink-0">
      <ErrorNote>All trading is stopped. {data.halt_reason}</ErrorNote>
    </div>
  );
  if (!data.spaces && !data.ai_spaces.length)
    return (
      <Page title="Desk">
        {halted}
        <FirstRun tested={data.recent_runs.length > 0} />
      </Page>
    );
  const start = data.equity - data.day_pnl;
  // Pointing at the chart turns the figure into that moment's.
  const then = at === null ? null : points[at];

  return (
    <Page
      title="Desk"
      name="desk"
      fill
      views={<Tabs label="Time shown" value={range.id} onChange={setRange} options={RANGES} />}
      lower={
        <div className="@container min-h-0 flex-1 overflow-auto">
          <SpaceTable rows={data.space_rows} aiRows={data.ai_spaces} />
        </div>
      }
      inspector={
        <>
          <Block title="Allocation">
            <Allocation data={data} />
          </Block>
          <Block title="Recent">
            <Recent data={data} />
          </Block>
        </>
      }
      inspectorLabel="Allocation and recent trades"
    >
      {halted}
      <div className="shrink-0">
        <p className="type-wide text-hero font-medium tracking-[-0.03em]">{money(then ? then.equity : data.equity)}</p>
        <p className="mt-1 flex flex-wrap gap-x-5 text-soft">
          {then ? (
            <>
              <span>{moment(then.at)}</span>
              <span>Benchmarks {money(then.benchmark)}</span>
            </>
          ) : (
            <>
              <span className={tone(data.day_pnl)}>
                {moneyChange(data.day_pnl)} ({pctChange(start ? data.day_pnl / start : 0, 2)}) today
              </span>
              <span>{pct(data.exposure, 0)} invested</span>
            </>
          )}
        </p>
      </div>
      {points.length > 2 && (
        <div className="mt-4 flex min-h-32 flex-1 flex-col">
          <TimeChart title="Value of all spaces" height="fill" names cursor={[at, setAt]} times={points.map((p) => p.at)} format={(v) => money(v, 0)} timeLabel={moment} series={series} />
        </div>
      )}
    </Page>
  );
}
