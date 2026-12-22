"use client";

import { useMemo, useState } from "react";
import { Lock } from "lucide-react";
import { TimeChart } from "@/components/charts";
import { Button, Tabs } from "@/components/ui";
import { type Report } from "@/lib/api";
import { day, money, pct } from "@/lib/format";

const STAKE = 10_000;

export function GrowthChart({ report, onAskOpen }: { report: Report; onAskOpen: () => void }) {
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
        <h2 className="type-wide text-section font-semibold">{growth ? `What ${money(STAKE)} became` : "How far below its peak"}</h2>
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
      </div>
    </div>
  );
}
