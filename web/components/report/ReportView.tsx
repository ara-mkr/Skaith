"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { MonthGrid, RangeStrip, YearBars } from "@/components/charts";
import { FundDialog } from "@/components/FundDialog";
import { Rules } from "@/components/Rules";
import { ActionLabel, Block, Button, Facts, GradeMark, Menu, Page, Section, buttonClass, table } from "@/components/ui";
import { type Report } from "@/lib/api";
import { run } from "@/lib/commands";
import { cn, day, dollars as money, dollarChange as moneyChange, pct, pctChange, price, ratio, tone } from "@/lib/format";
import { PRINTS, useMod } from "@/lib/shortcuts";
import { useToast } from "@/components/ToastProvider";
import { StatRows } from "./StatRows";
import { GrowthChart } from "./GrowthChart";
import { BarList } from "./BarList";
import { OpenSeal } from "./OpenSeal";
import { Verdict } from "./Verdict";

const copyLink = () => navigator.clipboard.writeText(location.href.replace(/&ask=\w+/, ""));

export function ReportView({ report, onChange, asked = false }: { report: Report; onChange: (r: Report) => void; /** Came here to start a space. */ asked?: boolean }) {
  const [dialog, setDialog] = useState<"" | "seal" | "fund">(asked ? "fund" : "");
  const mod = useMod();
  const toast = useToast();
  const [allTrades, setAllTrades] = useState(false);
  const names: [string, string] = ["Strategy", report.spec.benchmark];
  const h = report.holdout;
  const nudges = [...report.perturbations].sort((a, b) => a.sharpe - b.sharpe);
  const shownTrades = allTrades ? report.trades : report.trades.slice(0, 12);

  // Once the verdict has scrolled away the toolbar shows it, beside the name and the way to start a space.
  const verdict = useRef<HTMLDivElement>(null);
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    if (!verdict.current) return;
    const watch = new IntersectionObserver(([entry]) => setScrolled(!entry.isIntersecting));
    watch.observe(verdict.current);
    return () => watch.disconnect();
  }, []);

  const details = (
    <>
      <Block title="Against the benchmark">
        <StatRows mine={report.strategy} other={report.benchmark} benchmark={report.spec.benchmark} />
      </Block>
      <Block title="Rules">
        <Rules rules={report.rules} />
      </Block>
      <Block title="Method">
        <Facts
          rows={[
            ["Prices", { yahoo: "Yahoo Finance", kraken: "Kraken" }[report.data[0]?.source] ?? report.data[0]?.source],
            ["From", day(report.start)],
            ["To", day(report.end)],
            ["Price data", report.data_fingerprint],
            ["Strategy", report.spec_fingerprint],
            ["Engine", report.engine_version],
          ]}
        />
        <p className="mt-2 text-muted">
          Dividend-adjusted daily closes. Decisions use closed days only and fill at the next open with fees, spread and market impact. Cash earns
          nothing. The same inputs always give the same report.
        </p>
      </Block>
    </>
  );

  return (
    <Page
      title={report.spec.name}
      back={{ href: "/research", label: "Research" }}
      views={scrolled && <GradeMark grade={report.verdict.grade} />}
      actions={
        <>
          <Link className={buttonClass("plain", true)} href={`/copilot?run=${report.id}`} aria-label="Ask about this">
            <ActionLabel verb="Ask" rest="about this" />
          </Link>
          <Button small look="primary" onClick={() => setDialog("fund")} aria-label="Start a space">
            <ActionLabel verb="Start" rest="a space" more />
          </Button>
          <Menu
            label="More actions"
            items={[
              ...(PRINTS ? [{ label: "Print or save as PDF…", hint: `${mod}P`, onSelect: () => run("print") }] : []),
              { label: "Copy link", onSelect: () => void copyLink().then(() => toast("info", "Link copied", "It opens on this computer while Skaith is running.")) },
            ]}
          />
        </>
      }
      inspectorLabel="Figures and rules"
      inspector={details}
    >
      <div ref={verdict} data-report>
        <Verdict report={report} />
      </div>
      {(h || report.warnings.length > 0) && (
        <div className="mt-4 max-w-[72ch] space-y-1">
          {h && <p className={cn("dot", h.passed ? "text-ink" : "text-soft", h.passed ? "[--dot:var(--brand)]" : "[--dot:var(--down)]")}>{h.summary}</p>}
          {report.warnings.map((w) => (
            <p key={w} className="dot text-soft [--dot:var(--warn)]">
              {w}
            </p>
          ))}
        </div>
      )}

      <div className="mt-8">
        <GrowthChart report={report} onAskOpen={() => setDialog("seal")} />
      </div>

      <Section title="Yearly returns">
        <YearBars rows={report.yearly} names={names} />
      </Section>

      {report.stress.length > 0 && (
        <Section title="Past crises" note="Return over each period, against the benchmark.">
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
                    <td className={cn("text-right font-medium", tone(s.strategy))}>{pctChange(s.strategy)}</td>
                    <td className={cn("text-right", tone(s.benchmark))}>{pctChange(s.benchmark)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      )}

      <div className="mt-8 grid gap-x-12 gap-y-8 @3xl:grid-cols-2">
        <Section className="min-w-0" title="Higher costs and later orders" note="Sharpe with higher costs, or orders a day late.">
          <BarList format={(v) => ratio(v)} rows={report.cost_stress.map((c) => ({ label: c.scenario, value: c.sharpe, base: c.scenario === "Normal costs" }))} />
        </Section>
        {nudges.length > 0 && (
          <Section className="min-w-0" title="Sensitivity to settings" note="Sharpe after moving one setting by 20%.">
            <BarList format={(v) => ratio(v)} rows={[{ label: "As tested", value: report.strategy.sharpe, base: true }, ...nudges.map((n) => ({ label: n.change.replace(" -> ", " to "), value: n.sharpe }))].slice(0, 11)} />
          </Section>
        )}
        <Section className="min-w-0" title="Reshuffled histories" note="500 simulated histories built from this one. The bar spans 9 in 10 of them.">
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
          <Section className="min-w-0" title="Profit by symbol" note={`On a start of ${money(100_000)}.`}>
            <BarList format={(v) => moneyChange(Math.round(v / 1000), 0) + "k"} rows={report.contributions.map((c) => ({ label: `${c.symbol}, ${c.trades} trades`, value: c.pnl }))} />
          </Section>
        )}
      </div>

      <Section title="Monthly returns">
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
                  <td className="font-medium">{t.symbol}</td>
                  <td className="text-soft">{day(t.entry_date)}</td>
                  <td className="text-soft">{day(t.exit_date)}</td>
                  <td className="text-right text-soft">{t.days}</td>
                  <td className="text-right">{price(t.entry_price)}</td>
                  <td className="text-right">{price(t.exit_price)}</td>
                  <td className={cn("text-right", tone(t.return))}>{pctChange(t.return)}</td>
                  <td className={cn("text-right font-medium", tone(t.net_pnl))}>{moneyChange(t.net_pnl, 0)}</td>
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

      <div className="hidden print:mt-6 print:block">{details}</div>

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
