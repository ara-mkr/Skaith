"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { Lock } from "lucide-react";
import { MonthGrid, RangeStrip, TimeChart, YearBars } from "@/components/charts";
import { FundDialog } from "@/components/FundDialog";
import { Rules } from "@/components/Rules";
import { useToast } from "@/components/ToastProvider";
import { Button, Dialog, ErrorNote, GradeMark, Page, PassMark, Section, Tabs, buttonClass, table } from "@/components/ui";
import { post, type Report, type Stats } from "@/lib/api";
import { cn, day, money, moneyChange, pct, pctChange, price, ratio, tone } from "@/lib/format";

const STAKE = 10_000;

function StatRows({ mine, other, names }: { mine: Stats; other: Stats; names: [string, string] }) {
  const rows: [string, string, string][] = [
    ["Return a year", pct(mine.cagr), pct(other.cagr)],
    ["Sharpe", ratio(mine.sharpe), ratio(other.sharpe)],
    ["Worst fall", pct(mine.max_drawdown), pct(other.max_drawdown)],
    ["Volatility", pct(mine.volatility), pct(other.volatility)],
    ["Worst day", pct(mine.worst_day), pct(other.worst_day)],
    ["Longest time under water", `${(mine.longest_drawdown_days / 365).toFixed(1)} years`, `${(other.longest_drawdown_days / 365).toFixed(1)} years`],
  ];
  return (
    <table className="type-narrow w-full text-[14px]">
      <thead className="text-muted">
        <tr>
          <th />
          <th className="pb-2 pl-4 text-right font-medium">{names[0]}</th>
          <th className="pb-2 pl-4 text-right font-medium">{names[1]}</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(([label, a, b]) => (
          <tr key={label} className="border-t border-line">
            <td className="py-1.5 text-soft">{label}</td>
            <td className="py-1.5 pl-4 text-right font-semibold">{a}</td>
            <td className="py-1.5 pl-4 text-right text-soft">{b}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function OpenSeal({ report, onClose, onOpened }: { report: Report; onClose: () => void; onOpened: (r: Report) => void }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function open() {
    setBusy(true);
    setError("");
    try {
      const next = await post<Report>(`/research/runs/${report.id}/holdout`);
      onOpened(next);
      toast(next.holdout?.passed ? "good" : "bad", next.holdout?.passed ? "It held up" : "It did not hold up", next.holdout?.summary);
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not open the sealed data");
      setBusy(false);
    }
  }
  return (
    <Dialog title="Break the seal?" onClose={onClose}>
      <p className="text-soft">
        Everything since {day(report.holdout_start)} has been kept out of this strategy&apos;s research. Opening it is the fairest
        test available, and it only works once. After that this exact strategy can never be tested on unseen data again.
      </p>
      <p className="mt-3 text-soft">
        {report.checks.every((c) => c.passed)
          ? "It passes every research check, so this is the right time."
          : `It still fails ${report.checks.filter((c) => !c.passed).length} research checks. Consider improving it first.`}
      </p>
      <div className="mt-3">
        <ErrorNote>{error}</ErrorNote>
      </div>
      <div className="mt-5 flex justify-end gap-2">
        <Button look="quiet" onClick={onClose}>
          Keep it sealed
        </Button>
        <Button look="seal" busy={busy} onClick={open}>
          Break the seal
        </Button>
      </div>
    </Dialog>
  );
}

function GrowthChart({ report, onAskOpen }: { report: Report; onAskOpen: () => void }) {
  const [view, setView] = useState<"growth" | "drops">("growth");
  const [log, setLog] = useState(true);
  const h = report.holdout;
  const names: [string, string] = [report.spec.name, `Holding ${report.spec.benchmark}`];

  const { times, mine, other, dropMine, dropOther } = useMemo(() => {
    const c = report.curve;
    const last = c[c.length - 1];
    const extra = h?.curve ?? [];
    let peakA = Math.max(...c.map((p) => p.strategy));
    let peakB = Math.max(...c.map((p) => p.benchmark));
    const tail = extra.map((p) => {
      const a = last.strategy * p.strategy;
      const b = last.benchmark * p.benchmark;
      peakA = Math.max(peakA, a);
      peakB = Math.max(peakB, b);
      return { date: p.date, a, b, da: a / peakA - 1, db: b / peakB - 1 };
    });
    return {
      times: [...c.map((p) => p.date), ...tail.map((p) => p.date)],
      mine: [...c.map((p) => p.strategy * STAKE), ...tail.map((p) => p.a * STAKE)],
      other: [...c.map((p) => p.benchmark * STAKE), ...tail.map((p) => p.b * STAKE)],
      dropMine: [...c.map((p) => p.drawdown), ...tail.map((p) => p.da)],
      dropOther: [...c.map((p) => p.benchmark_drawdown), ...tail.map((p) => p.db)],
    };
  }, [report.curve, h]);

  const share = h
    ? 0
    : Math.min(
        0.3,
        (Date.now() - Date.parse(report.holdout_start)) / (Date.now() - Date.parse(report.start)),
      );
  const growth = view === "growth";
  return (
    <div className="rounded-lg border border-line bg-panel p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h2 className="type-wide text-base font-semibold">{growth ? `What ${money(STAKE)} became` : "How far below its peak"}</h2>
        <div className="flex gap-2">
          {growth && (
            <Button small look="quiet" aria-pressed={log} onClick={() => setLog(!log)}>
              {log ? "Log scale" : "Linear scale"}
            </Button>
          )}
          <Tabs
            label="Chart view"
            value={view}
            onChange={setView}
            options={[
              { id: "growth", label: "Growth" },
              { id: "drops", label: "Drawdowns" },
            ]}
          />
        </div>
      </div>
      <div className={h ? "unseal" : ""} key={h ? "open" : "sealed"}>
        <TimeChart
          title={growth ? "Growth of the strategy and its benchmark" : "Drawdowns"}
          times={times}
          format={growth ? (v) => money(v, 0) : (v) => pct(v, 0)}
          timeLabel={day}
          height={growth ? 340 : 260}
          log={growth && log}
          zero={!growth}
          series={[
            { key: "s", label: names[0], color: "var(--strategy)", values: growth ? mine : dropMine, fill: !growth },
            { key: "b", label: names[1], color: "var(--muted)", values: growth ? other : dropOther },
          ]}
          marks={[
            { at: report.validation_start, label: "Later period" },
            ...(h ? [{ at: h.start, label: "Seal broken here" }] : []),
          ]}
          sealed={
            h
              ? undefined
              : {
                  share,
                  content: (
                    <button
                      type="button"
                      onClick={onAskOpen}
                      className="flex max-w-full flex-col items-center gap-1 rounded-md bg-panel/90 px-3 py-2 text-center text-[13px] text-seal hover:bg-panel"
                    >
                      <Lock className="size-4" aria-hidden />
                      <span className="font-medium">Sealed</span>
                      <span className="hidden text-soft sm:block">since {day(report.holdout_start)}</span>
                    </button>
                  ),
                }
          }
        />
      </div>
    </div>
  );
}

function BarList({ rows, format }: { rows: { label: string; value: number; base?: boolean }[]; format: (v: number) => string }) {
  const top = Math.max(0.01, ...rows.map((r) => Math.abs(r.value)));
  return (
    <ul className="space-y-1.5 text-[13.5px]">
      {rows.map((r) => (
        <li key={r.label} className="grid grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_3.5rem] items-center gap-3">
          <span className={cn("truncate", r.base ? "text-ink" : "text-soft")} title={r.label}>
            {r.label}
          </span>
          <span className="h-2 rounded-[2px]" style={{ width: `${(Math.abs(r.value) / top) * 100}%`, background: r.value < 0 ? "var(--down)" : r.base ? "var(--strategy)" : "var(--line-strong)" }} />
          <span className="text-right font-semibold">{format(r.value)}</span>
        </li>
      ))}
    </ul>
  );
}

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
