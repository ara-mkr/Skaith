"use client";

import { useMemo, useState } from "react";
import { Lock } from "lucide-react";
import { TimeChart } from "@/components/charts";
import { Button } from "@/components/ui";
import { type Report } from "@/lib/api";
import { cn, day, dollars as money, pct } from "@/lib/format";
import { useLayout } from "@/lib/layout";

const STAKE = 10_000;

/** Growth, and under it on the same dates how far each line was below its peak. Pointing at one points at both. */
export function GrowthChart({
  report,
  onAskOpen,
  small = false,
}: {
  report: Report;
  onAskOpen?: () => void;
  /** Only the growth, for a narrow pane. */
  small?: boolean;
}) {
  const [log, setLog] = useLayout<boolean>("report.log", true);
  const cursor = useState<number | null>(null);
  const h = report.holdout;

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
  const marks = [{ at: report.validation_start, label: "Later period" }, ...(h ? [{ at: h.start, label: "Sealed data from here" }] : [])];
  const line = (key: string, label: string, color: string, values: number[], fill = false) => ({ key, label, color, values, fill });

  return (
    <div className={h ? "unseal" : ""} key={h ? "open" : "sealed"}>
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 className={small ? "font-semibold" : "type-wide text-section font-semibold"}>What {money(STAKE)} became</h2>
        <Button small look="quiet" aria-pressed={log} title="Equal steps for equal percentages" onClick={() => setLog(!log)} className={cn(log && "bg-raised text-ink")}>
          Log
        </Button>
      </div>
      <TimeChart
        title="Growth of the strategy and its benchmark"
        times={times}
        format={(v) => money(v, 0)}
        timeLabel={day}
        height={small ? 180 : 320}
        log={log}
        cursor={cursor}
        noDates={!small}
        series={[line("s", "Strategy", "var(--strategy)", mine), line("b", `Holding ${report.spec.benchmark}`, "var(--muted)", other)]}
        marks={small ? [] : marks}
        sealed={
          h
            ? undefined
            : {
                share,
                content: !onAskOpen ? (
                  <Lock className="size-4 text-seal" aria-label={`Sealed since ${day(report.holdout_start)}`} />
                ) : (
                  <button
                    type="button"
                    onClick={onAskOpen}
                    className="flex max-w-full flex-col items-center gap-1 rounded-md bg-panel/90 px-3 py-2 text-center text-body text-seal hover:bg-panel"
                  >
                    <Lock className="size-4" aria-hidden />
                    <span className="font-medium">Sealed</span>
                    <span className="hidden text-soft sm:block">since {day(report.holdout_start)}</span>
                  </button>
                ),
              }
        }
      />
      {!small && (
        <>
          <h3 className="mt-4 mb-1 font-semibold">Below its peak</h3>
      <TimeChart
        title="How far the strategy and its benchmark were below their peaks"
        times={times}
        format={(v) => pct(v, 0)}
        timeLabel={day}
        height={150}
        zero
        cursor={cursor}
        series={[line("s", "Strategy", "var(--strategy)", dropMine, true), line("b", `Holding ${report.spec.benchmark}`, "var(--muted)", dropOther)]}
        sealed={h ? undefined : { share, content: null }}
      />
        </>
      )}
    </div>
  );
}
