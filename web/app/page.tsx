"use client";

import Link from "next/link";
import { TimeChart } from "@/components/charts";
import { SpaceTable } from "@/components/SpaceTable";
import { Block, Button, ErrorNote, GradeMark, Loading, Page, buttonClass } from "@/components/ui";
import type { Overview } from "@/lib/api";
import { run } from "@/lib/commands";
import { ago, moment, money, moneyChange, pct, pctChange, tone } from "@/lib/format";
import { useApi } from "@/lib/hooks";

function FirstSteps({ hasRuns }: { hasRuns: boolean }) {
  const steps = [
    { done: hasRuns, title: "Test a strategy", body: "Pick a published strategy or describe your own. It is tested on decades of real prices.", href: "/research", action: "Go to research" },
    { done: false, title: "Open sealed data", body: "The latest fifth of history is kept hidden. Opening it once shows whether the result holds on unseen data.", href: "/research", action: "See reports" },
    { done: false, title: "Start a space", body: "Run the strategy forward with a loss limit, and be notified of gains and losses.", href: "/spaces", action: "See spaces" },
  ];
  return (
    <ol className="border-t border-line">
      {steps.map((s, i) => (
        <li key={s.title} className="flex items-center gap-6 border-b border-line py-3">
          <p className="w-32 shrink-0 font-semibold">
            {i + 1}. {s.title}
          </p>
          <p className="flex-1 text-soft">{s.body}</p>
          <Link href={s.href} className={buttonClass("plain", true)}>
            {s.action}
          </Link>
        </li>
      ))}
    </ol>
  );
}

function Inspector({ data }: { data: Overview }) {
  return (
    <>
      {data.allocations.length > 0 && (
        <Block title="Holdings">
          <ul className="type-narrow space-y-1">
            {data.allocations.slice(0, 12).map((a) => (
              <li key={a.symbol} className="grid grid-cols-[4.5rem_1fr_4rem_2.25rem] items-center gap-2">
                <Link href={`/chart?symbol=${encodeURIComponent(a.symbol)}`} className="font-semibold hover:underline">
                  {a.symbol}
                </Link>
                <span className="h-1 bg-line">
                  <span className="block h-1 bg-soft" style={{ width: `${Math.min(100, a.weight * 100)}%` }} />
                </span>
                <span className="text-right">{money(a.value, 0)}</span>
                <span className="text-right text-muted">{pct(a.weight, 0)}</span>
              </li>
            ))}
          </ul>
        </Block>
      )}
      {data.recent_events.length > 0 && (
        <Block title="Recent activity">
          <ul className="space-y-2">
            {data.recent_events.slice(0, 9).map((e, i) => (
              <li key={i} className={e.kind === "halt" ? "text-down" : e.kind === "warning" ? "text-warn" : "text-soft"}>
                <span className="flex justify-between gap-3 text-meta text-muted">
                  <Link href={`/space?id=${e.space_id}`} className="truncate font-medium hover:text-ink hover:underline">
                    {e.space}
                  </Link>
                  <span className="shrink-0">{ago(e.at)}</span>
                </span>
                {e.text}
              </li>
            ))}
          </ul>
        </Block>
      )}
      {data.recent_runs.length > 0 && (
        <Block title="Latest reports">
          <ul className="-mx-2">
            {data.recent_runs.map((r) => (
              <li key={r.id}>
                <Link href={`/report?id=${r.id}`} className="flex h-7 cursor-default items-center justify-between gap-3 rounded-md px-2 hover:bg-raised">
                  <span className="truncate">{r.name}</span>
                  <GradeMark grade={r.grade} className="shrink-0 text-meta" />
                </Link>
              </li>
            ))}
          </ul>
        </Block>
      )}
    </>
  );
}

function FirstRun({ data }: { data: Overview }) {
  return (
    <>
      <h2 className="type-wide max-w-[24ch] text-figure font-medium">Set up your first AI space</h2>
      <p className="mt-3 max-w-[60ch] text-soft">
        An AI space writes trading strategies, tests them on decades of real prices and trades the ones that pass its checks. It has a loss limit, and
        closes when that is reached. Start with practice money, or use your own broker account at your own risk.
      </p>
      <Button look="primary" className="mt-6 mb-10" onClick={() => run("new-space")}>
        New AI space…
      </Button>
      <p className="mb-4 text-soft">Or run a strategy yourself:</p>
      <FirstSteps hasRuns={data.recent_runs.length > 0} />
    </>
  );
}

export default function DeskPage() {
  const { data, error, reload } = useApi<Overview>("/overview", 15_000);
  if (!data) return <Page title="Desk">{error ? <ErrorNote retry={reload}>{error}</ErrorNote> : <Loading label="Opening the desk" shape="figure" />}</Page>;
  const halted = data.halted && (
    <div className="mb-4 shrink-0">
      <ErrorNote>All trading is stopped. {data.halt_reason}</ErrorNote>
    </div>
  );
  if (!data.spaces)
    return (
      <Page title="Desk" inspector={data.recent_runs.length > 0 && <Inspector data={data} />}>
        {halted}
        <FirstRun data={data} />
      </Page>
    );
  const start = data.equity - data.day_pnl;

  return (
    <Page
      title="Desk"
      name="desk"
      fill
      lower={
        <div className="@container min-h-0 flex-1 overflow-auto">
          <SpaceTable rows={data.space_rows} aiRows={data.ai_spaces} />
        </div>
      }
      inspector={<Inspector data={data} />}
      inspectorLabel="Holdings and news"
    >
      {halted}
      <div className="shrink-0">
        <p className="type-wide text-hero font-medium tracking-[-0.03em]">{money(data.equity)}</p>
        <p className="mt-1 flex flex-wrap gap-x-5 text-soft">
          <span className={tone(data.day_pnl)}>
            {moneyChange(data.day_pnl)} ({pctChange(start ? data.day_pnl / start : 0, 2)}) today
          </span>
          <span>{pctChange(data.capital ? data.total_pnl / data.capital : 0, 2)} since start</span>
          <span>{pct(data.exposure, 0)} invested</span>
        </p>
      </div>
      {data.curve.length > 2 && (
        <div className="mt-4 flex min-h-32 flex-1 flex-col">
          <TimeChart
            title="Value of all spaces"
            height="fill"
            times={data.curve.map((p) => p.at)}
            format={(v) => money(v, 0)}
            timeLabel={moment}
            series={[
              { key: "e", label: "Your spaces", color: "var(--strategy)", values: data.curve.map((p) => p.equity) },
              { key: "b", label: "Benchmarks", color: "var(--muted)", values: data.curve.map((p) => p.benchmark) },
            ]}
          />
        </div>
      )}
    </Page>
  );
}
