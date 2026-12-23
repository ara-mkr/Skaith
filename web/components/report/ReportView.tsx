"use client";

import Link from "next/link";
import { useState } from "react";
import { MonthGrid, RangeStrip, YearBars } from "@/components/charts";
import { FundDialog } from "@/components/FundDialog";
import { Rules } from "@/components/Rules";
import { Button, GradeMark, Page, PassMark, Section, buttonClass, table } from "@/components/ui";
import { type Report } from "@/lib/api";
import { cn, day, money, moneyChange, pct, pctChange, price, ratio, tone } from "@/lib/format";
import { StatRows } from "./StatRows";
import { GrowthChart } from "./GrowthChart";
import { BarList } from "./BarList";
import { OpenSeal } from "./OpenSeal";

export function ReportView({ report, onChange }: { report: Report; onChange: (r: Report) => void }) {
  const [dialog, setDialog] = useState<"" | "seal" | "fund">("");
  const [allTrades, setAllTrades] = useState(false);
  const passed = report.checks.filter((c) => c.passed).length;
  const names: [string, string] = ["Strategy", report.spec.benchmark];
  const h = report.holdout;
  const nudges = [...report.perturbations].sort((a, b) => a.sharpe - b.sharpe);
  const shownTrades = allTrades ? report.trades : report.trades.slice(0, 12);

  return (
    <Page
      title={report.spec.name}
      actions={
        <>
          <Link className={buttonClass("plain")} href={`/copilot?run=${report.id}`}>
            Ask about this
          </Link>
          <Button look="primary" onClick={() => setDialog("fund")}>
            Start a space
          </Button>
        </>
      }
    >
      <div className="grid gap-x-12 gap-y-6 lg:grid-cols-[minmax(0,1fr)_380px]">
        <div>
          <GradeMark grade={report.verdict.grade} className="text-sm" />
          <p className="type-wide mt-1 text-xl leading-snug font-semibold">{report.verdict.headline}</p>
          <p className="mt-1 max-w-[62ch] text-soft">{report.verdict.summary}</p>
          {h && (
            <p className={cn("mt-3 max-w-[62ch] border-l-2 border-seal pl-3", h.passed ? "text-ink" : "text-soft")}>{h.summary}</p>
          )}
          {report.warnings.map((w) => (
            <p key={w} className="mt-3 max-w-[62ch] border-l-2 border-warn pl-3 text-soft">
              {w}
            </p>
          ))}
          <div className="mt-5">
            <Rules rules={report.rules} />
          </div>
        </div>
        <StatRows mine={report.strategy} other={report.benchmark} names={names} />
      </div>

      <div className="mt-8">
        <GrowthChart report={report} onAskOpen={() => setDialog("seal")} />
      </div>

      <Section
        title={`${passed} of ${report.checks.length} checks passed`}
        note="Each one is an attempt to show the result is luck, a mistake, or too fragile to trade."
      >
        <ul className="grid border-t border-line md:grid-cols-2 md:gap-x-10">
          {report.checks.map((c) => (
            <li key={c.id} className="border-b border-line">
              <details className="group">
                <summary className="flex list-none items-center gap-3 py-2.5">
                  <PassMark passed={c.passed} critical={c.critical} />
                  <span className="min-w-0 flex-1">{c.label}</span>
                  <span className="type-narrow text-right text-[13.5px] text-soft">{c.value}</span>
                </summary>
                <p className="pb-3 pl-7 text-[13.5px] text-muted">
                  Needs {c.threshold}. {c.why}
                </p>
              </details>
            </li>
          ))}
        </ul>
      </Section>

      <Section title="Year by year">
        <YearBars rows={report.yearly} names={names} />
      </Section>

      {report.stress.length > 0 && (
        <Section title="In past crises" note="Return over each period, against the benchmark.">
          <div className={table.wrap}>
            <table className={table.root}>
              <thead className={table.head}>
                <tr>
                  <th>Period</th>
                  <th>Dates</th>
                  <th className="text-right">Strategy</th>
                  <th className="text-right">{report.spec.benchmark}</th>
                </tr>
              </thead>
              <tbody>
                {report.stress.map((s) => (
                  <tr key={s.name} className={table.row}>
                    <td>{s.name}</td>
                    <td className="text-muted">
                      {day(s.start)} to {day(s.end)}
                    </td>
                    <td className={cn("text-right font-semibold", tone(s.strategy))}>{pctChange(s.strategy)}</td>
                    <td className={cn("text-right", tone(s.benchmark))}>{pctChange(s.benchmark)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      )}

      <div className="grid gap-x-12 lg:grid-cols-2">
        <Section title="If trading were harder" note="Sharpe with higher costs, or orders a day late.">
          <BarList format={(v) => ratio(v)} rows={report.cost_stress.map((c) => ({ label: c.scenario, value: c.sharpe, base: c.scenario === "Normal costs" }))} />
        </Section>
        {nudges.length > 0 && (
          <Section title="If the settings were a little different" note="Sharpe after moving one setting by 20%.">
            <BarList format={(v) => ratio(v)} rows={[{ label: "As tested", value: report.strategy.sharpe, base: true }, ...nudges.map((n) => ({ label: n.change, value: n.sharpe }))].slice(0, 11)} />
          </Section>
        )}
        <Section title="If history had shuffled differently" note="500 simulated histories built from this one. The bar spans 9 in 10 of them.">
          <div className="space-y-5">
            <div>
              <p className="text-soft">Sharpe</p>
              <RangeStrip low={report.monte_carlo.sharpe.p05} mid={report.monte_carlo.sharpe.p50} high={report.monte_carlo.sharpe.p95} format={(v) => ratio(v)} />
            </div>
            <div>
              <p className="text-soft">Worst fall</p>
              <RangeStrip low={report.monte_carlo.max_drawdown.p05} mid={report.monte_carlo.max_drawdown.p50} high={report.monte_carlo.max_drawdown.p95} format={(v) => pct(v, 0)} />
            </div>
          </div>
        </Section>
        {report.contributions.length > 1 && (
          <Section title="Where the money came from" note={`Profit by symbol on ${money(100_000)}.`}>
            <BarList format={(v) => moneyChange(Math.round(v / 1000), 0) + "k"} rows={report.contributions.map((c) => ({ label: `${c.symbol}, ${c.trades} trades`, value: c.pnl }))} />
          </Section>
        )}
      </div>

      <Section title="Month by month">
        <MonthGrid rows={report.monthly} />
      </Section>

      <Section
        title="Trades"
        note={`${report.trade_count.toLocaleString()} in all. ${pct(report.hit_rate, 0)} made money, held ${report.avg_hold_days.toFixed(0)} days on average, invested ${pct(report.exposure, 0)} of the time.`}
      >
        <div className={table.wrap}>
          <table className={table.root}>
            <thead className={table.head}>
              <tr>
                <th>Symbol</th>
                <th>Bought</th>
                <th>Sold</th>
                <th className="text-right">Days</th>
                <th className="text-right">In</th>
                <th className="text-right">Out</th>
                <th className="text-right">Return</th>
                <th className="text-right">Profit</th>
              </tr>
            </thead>
            <tbody>
              {shownTrades.map((t, i) => (
                <tr key={i} className={table.row}>
                  <td className="font-semibold">{t.symbol}</td>
                  <td className="text-soft">{day(t.entry_date)}</td>
                  <td className="text-soft">{day(t.exit_date)}</td>
                  <td className="text-right text-soft">{t.days}</td>
                  <td className="text-right">{price(t.entry_price)}</td>
                  <td className="text-right">{price(t.exit_price)}</td>
                  <td className={cn("text-right", tone(t.return))}>{pctChange(t.return)}</td>
                  <td className={cn("text-right font-semibold", tone(t.net_pnl))}>{moneyChange(t.net_pnl, 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {report.trades.length > 12 && (
          <Button small look="quiet" className="mt-2" onClick={() => setAllTrades(!allTrades)}>
            {allTrades ? "Show fewer" : `Show the latest ${report.trades.length}`}
          </Button>
        )}
      </Section>

      <Section title="How this was made">
        <p className="max-w-[80ch] text-[13.5px] text-muted">
          Dividend-adjusted daily closes from {report.data[0]?.source}, {day(report.start)} to {day(report.end)}. Decisions use closed days
          only and fill at the next open with fees, spread and market impact. Cash earns nothing. Prices {report.data_fingerprint}, strategy{" "}
          {report.spec_fingerprint}, engine {report.engine_version}. The same inputs always give the same report.
        </p>
      </Section>

      {dialog === "seal" && <OpenSeal report={report} onClose={() => setDialog("")} onOpened={onChange} />}
      {dialog === "fund" && (
        <FundDialog
          runId={report.id}
          name={report.spec.name}
          grade={report.verdict.grade}
          stocks={!report.spec.benchmark.includes("/")}
          onClose={() => setDialog("")}
        />
      )}
    </Page>
  );
}
