"use client";

import { Spark } from "@/components/charts";
import { GradeMark } from "@/components/ui";
import { type Report } from "@/lib/api";
import { cn, pct, ratio } from "@/lib/format";
import { useApi } from "@/lib/hooks";

/** The result of a test, in the conversation. Pressing it opens the evidence beside it. */
export function ReportCard({ id, open, onOpen }: { id: string; open: boolean; onOpen: () => void }) {
  const { data } = useApi<Report>(`/research/runs/${id}`);
  if (!data) return null;
  const step = Math.max(1, Math.floor(data.curve.length / 60));
  return (
    <button type="button" aria-pressed={open} onClick={onOpen} className={cn("block w-full rounded-md border px-4 py-3 text-left hover:bg-raised", open ? "border-soft bg-raised" : "border-line-strong")}>
      <span className="flex items-start justify-between gap-4">
        <span className="min-w-0">
          <span className="block truncate font-semibold">{data.spec.name}</span>
          <GradeMark grade={data.verdict.grade} />
        </span>
        <Spark values={data.curve.filter((_, i) => i % step === 0).map((p) => p.strategy)} className="h-8 w-28 shrink-0" />
      </span>
      <span className="type-narrow mt-2 flex flex-wrap gap-x-5 text-soft">
        <span>
          Sharpe {ratio(data.strategy.sharpe)}, {data.spec.benchmark} {ratio(data.benchmark.sharpe)}
        </span>
        <span>{pct(data.strategy.cagr)} a year</span>
        <span>Worst fall {pct(data.strategy.max_drawdown, 0)}</span>
        <span>
          {data.checks.filter((c) => c.passed).length} of {data.checks.length} checks passed
        </span>
      </span>
    </button>
  );
}
