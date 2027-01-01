"use client";

import type { RunRow } from "@/lib/api";
import { day, ratio } from "@/lib/format";

const W = 120;
const H = 24;

export interface Span {
  from: number;
  to: number;
}

/** The years every line in a list is drawn across, so that they can be compared. */
export function spanOf(runs: RunRow[]): Span | null {
  const starts = runs.flatMap((r) => (r.seen_from ? [Date.parse(r.seen_from)] : []));
  if (!starts.length) return null;
  return { from: Math.min(...starts), to: Math.max(...runs.map((r) => Date.parse(r.created_at))) };
}

export const years = (span: Span) => `${new Date(span.from).getUTCFullYear()} to ${new Date(span.to).getUTCFullYear()}`;

/**
 * Growth of a strategy over its benchmark on a shared time axis. The heights are on a log scale of the row's own, with
 * both lines on it. What has not been looked at yet is hatched, as on the report.
 */
export function HistoryLine({ run, span }: { run: RunRow; span: Span }) {
  if (!run.seen_from || !run.seen_to || run.spark.length < 2) return null;
  const x = (at: number) => ((at - span.from) / (span.to - span.from || 1)) * W;
  const from = x(Date.parse(run.seen_from));
  const to = x(Date.parse(run.seen_to));
  const all = [...run.spark, ...run.benchmark_spark].map((v) => Math.log(Math.max(v, 1e-6)));
  const lo = Math.min(...all);
  const tall = Math.max(...all) - lo || 1;
  const path = (values: number[]) =>
    values
      .map((v, i) => {
        const across = from + (i / (values.length - 1)) * (to - from);
        const up = H - 1 - ((Math.log(Math.max(v, 1e-6)) - lo) / tall) * (H - 2);
        return `${i ? "L" : "M"}${across.toFixed(1)},${up.toFixed(1)}`;
      })
      .join("");
  const last = (values: number[]) => ratio(values[values.length - 1]);
  const label = `$1 became $${last(run.spark)} between ${day(run.seen_from)} and ${day(run.seen_to)}. In ${run.benchmark} it became $${last(run.benchmark_spark)}.${run.holdout === null ? " The data after that is sealed." : ""}`;
  return (
    <span title={label} className="relative block" style={{ width: W, height: H }}>
      <svg width={W} height={H} role="img" aria-label={label} className="block">
        <path d={path(run.benchmark_spark)} fill="none" stroke="var(--muted)" strokeOpacity={0.6} strokeWidth={1} />
        <path d={path(run.spark)} fill="none" stroke="var(--strategy)" strokeWidth={1.5} strokeLinejoin="round" />
      </svg>
      {run.holdout === null && <span aria-hidden className="seal-hatch absolute inset-y-0 border-l border-line-strong" style={{ left: to, right: 0 }} />}
    </span>
  );
}
