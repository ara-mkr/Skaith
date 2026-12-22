"use client";

import Link from "next/link";
import { Spark } from "@/components/charts";
import { GradeMark } from "@/components/ui";
import { type Report } from "@/lib/api";
import { pct, ratio } from "@/lib/format";
import { useApi } from "@/lib/hooks";

export function ReportCard({ id }: { id: string }) {
  const { data } = useApi<Report>(`/research/runs/${id}`);
  if (!data) return null;
  const step = Math.max(1, Math.floor(data.curve.length / 60));
  return (
    <Link href={`/report?id=${id}`} className="block rounded-lg border border-line-strong p-4 hover:bg-panel">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <p className="truncate font-semibold">{data.spec.name}</p>
          <GradeMark grade={data.verdict.grade} className="text-[13.5px]" />
        </div>
        <Spark values={data.curve.filter((_, i) => i % step === 0).map((p) => p.strategy)} className="h-10 w-32 shrink-0" />
      </div>
      <p className="mt-2 text-[13.5px] text-soft">
        Sharpe {ratio(data.strategy.sharpe)} against {ratio(data.benchmark.sharpe)} for {data.spec.benchmark}, {pct(data.strategy.cagr)} a year, worst fall{" "}
        {pct(data.strategy.max_drawdown, 0)}. {data.checks.filter((c) => c.passed).length} of {data.checks.length} checks passed.
      </p>
      <p className="mt-1 text-[13.5px] font-medium">Open the full report</p>
    </Link>
  );
}
