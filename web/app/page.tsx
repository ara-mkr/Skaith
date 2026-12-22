"use client";

import Link from "next/link";
import { useState } from "react";
import { TimeChart } from "@/components/charts";
import { AiSpaceCards, NewAiSpace } from "@/components/ai-spaces";
import { SpaceTable } from "@/components/SpaceTable";
import { Button, ErrorNote, GradeMark, Loading, Page, Section, buttonClass } from "@/components/ui";
import type { Overview } from "@/lib/api";
import { ago, cn, moment, money, moneyChange, pct, pctChange, ratio, tone } from "@/lib/format";
import { useApi } from "@/lib/hooks";

function FirstSteps({ hasRuns }: { hasRuns: boolean }) {
  const steps = [
    { done: hasRuns, title: "Test an idea", body: "Pick a published strategy or describe your own. It is tested on decades of real prices.", href: "/research", action: "Go to research" },
    { done: false, title: "Break the seal", body: "The latest fifth of history is kept hidden. Opening it once shows whether the result was real.", href: "/research", action: "See reports" },
    { done: false, title: "Fund a space", body: "Run it forward with a loss limit. You hear about gains and losses as they happen.", href: "/spaces", action: "See spaces" },
  ];
  return (
    <ol className="grid gap-px overflow-hidden rounded-lg border border-line bg-line md:grid-cols-3">
      {steps.map((s, i) => (
        <li key={s.title} className="flex flex-col bg-panel p-5">
          <p className="type-wide font-semibold">
            {i + 1}. {s.title}
          </p>
          <p className="mt-1 mb-4 flex-1 text-soft">{s.body}</p>
          <Link href={s.href} className={cn(buttonClass(i === (hasRuns ? 1 : 0) ? "primary" : "plain", true), "self-start")}>
            {s.action}
          </Link>
        </li>
      ))}
    </ol>
  );
}

export default function DeskPage() {
  const { data, error, reload } = useApi<Overview>("/overview", 15_000);
  const [adding, setAdding] = useState(false);
  if (!data) return <Page title="Desk">{error ? <ErrorNote retry={reload}>{error}</ErrorNote> : <Loading label="Opening the desk" />}</Page>;
  const funded = data.spaces > 0;
  const live = data.space_rows.some((s) => s.venue === "broker_live");

  return (
    <Page title="Desk">
      {data.halted && (
        <div className="mb-6">
          <ErrorNote>All trading is stopped. {data.halt_reason}</ErrorNote>
        </div>
      )}
      {funded ? (
        <>
          <p className="type-wide text-[28px] leading-tight font-semibold">
            {money(data.equity)}
            <span className={cn("ml-3 text-lg", tone(data.day_pnl))}>{moneyChange(data.day_pnl)} today</span>
          </p>
          <p className="mt-1 text-soft">
            {Math.abs(data.total_pnl) < 0.005 ? (
              "No change yet"
            ) : (
              <>
                {data.total_pnl > 0 ? "Up" : "Down"} <span className={tone(data.total_pnl)}>{money(Math.abs(data.total_pnl))}</span> (
                {pctChange(data.total_pnl / data.capital)})
              </>
            )}{" "}
            on {money(data.capital)} of {live ? "paper and real" : "paper"} money.{" "}
            {pct(data.exposure, 0)} is invested, the rest is cash.
          </p>
          {data.curve.length > 2 && (
            <div className="mt-6 rounded-lg border border-line bg-panel p-5">
              <TimeChart
                title="Value of all spaces"
                height={260}
                times={data.curve.map((p) => p.at)}
                format={(v) => money(v, 0)}
                timeLabel={moment}
                series={[
                  { key: "e", label: "Your spaces", color: "var(--strategy)", values: data.curve.map((p) => p.equity) },
                  { key: "b", label: "Same money in their benchmarks", color: "var(--muted)", values: data.curve.map((p) => p.benchmark) },
                ]}
              />
            </div>
          )}
          {data.ai_spaces.length > 0 && (
            <Section title="AI spaces">
              <AiSpaceCards rows={data.ai_spaces} />
            </Section>
          )}
          {data.space_rows.length > 0 && (
            <Section title="Strategies you run yourself">
              <SpaceTable rows={data.space_rows} />
            </Section>
          )}
        </>
      ) : (
        <>
          <div className="mb-8 rounded-lg border border-line-strong bg-panel p-8">
            <h2 className="type-wide max-w-[24ch] text-[30px] leading-tight font-semibold">Give an AI $100 and one job: grow it.</h2>
            <p className="mt-3 max-w-[60ch] text-soft">
              It writes trading strategies, tests them on decades of real prices and trades the ones that hold up. If it loses the money, it is shut
              down for good. The money is simulated until a strategy earns more trust than that.
            </p>
            <Button look="primary" className="mt-6" onClick={() => setAdding(true)}>
              Give an AI some money
            </Button>
          </div>
          <p className="mb-4 text-soft">Or do it yourself:</p>
          {adding && <NewAiSpace onClose={() => setAdding(false)} />}
          <FirstSteps hasRuns={data.recent_runs.length > 0} />
        </>
      )}

      <div className="grid grid-cols-1 gap-x-12 lg:grid-cols-2">
        {data.allocations.length > 0 && (
          <Section title="What you hold">
            <ul className="space-y-2">
              {data.allocations.slice(0, 10).map((a) => (
                <li key={a.symbol} className="grid grid-cols-[5rem_1fr_5rem_3.5rem] items-center gap-3">
                  <Link href={`/chart?symbol=${encodeURIComponent(a.symbol)}`} className="font-medium hover:underline">
                    {a.symbol}
                  </Link>
                  <span className="h-2 rounded-[2px] bg-strategy" style={{ width: `${Math.min(100, a.weight * 100)}%` }} />
                  <span className="text-right">{money(a.value, 0)}</span>
                  <span className="text-right text-muted">{pct(a.weight, 0)}</span>
                </li>
              ))}
            </ul>
          </Section>
        )}
        {data.recent_events.length > 0 && (
          <Section title="Lately">
            <ul className="space-y-2.5">
              {data.recent_events.slice(0, 9).map((e, i) => (
                <li key={i} className="flex justify-between gap-4">
                  <span className={cn("min-w-0", e.kind === "halt" ? "text-down" : e.kind === "warning" ? "text-warn" : "text-soft")}>
                    <Link href={`/space?id=${e.space_id}`} className="font-medium text-ink hover:underline">
                      {e.space}
                    </Link>{" "}
                    {e.text}
                  </span>
                  <span className="shrink-0 text-[13px] text-muted">{ago(e.at)}</span>
                </li>
              ))}
            </ul>
          </Section>
        )}
        {data.recent_runs.length > 0 && (
          <Section title="Latest reports">
            <ul>
              {data.recent_runs.map((r) => (
                <li key={r.id} className="border-b border-line last:border-0">
                  <Link href={`/report?id=${r.id}`} className="flex items-center justify-between gap-4 py-2 hover:bg-panel">
                    <span className="truncate">{r.name}</span>
                    <span className="flex shrink-0 items-center gap-4 text-[13.5px]">
                      <span className="text-soft">Sharpe {ratio(r.sharpe)}</span>
                      <GradeMark grade={r.grade} className="w-36" />
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </Section>
        )}
      </div>
    </Page>
  );
}
