"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { Ago, DataTable, GradeMark, showMenu, type DataColumn } from "@/components/ui";
import { type RunRow } from "@/lib/api";
import { pct, ratio } from "@/lib/format";
import { gradeRank } from "./grade";
import { Sealed } from "./Sealed";

const wide = "hidden @3xl:table-cell";

const COLUMNS: DataColumn<RunRow>[] = [
  {
    id: "name",
    label: "Strategy",
    by: (r) => r.name,
    className: "w-full",
    look: "max-w-0 truncate font-semibold",
    tip: (r) => r.name,
    cell: (r) => (
      <Link href={`/report?id=${r.id}`} onClick={(e) => e.stopPropagation()} className="cursor-default">
        {r.name}
      </Link>
    ),
  },
  { id: "evidence", label: "Evidence", by: (r) => gradeRank(r.grade), cell: (r) => <GradeMark grade={r.grade} /> },
  { id: "checks", label: "Checks", title: "Checks passed", number: true, by: (r) => r.checks_passed / (r.checks_total || 1), className: wide, cell: (r) => `${r.checks_passed}/${r.checks_total}` },
  { id: "sharpe", label: "Sharpe", number: true, by: (r) => r.sharpe, look: "font-semibold", cell: (r) => ratio(r.sharpe) },
  { id: "benchmark", label: "Benchmark", title: "Sharpe of the benchmark", number: true, by: (r) => r.benchmark_sharpe, className: wide, look: "text-muted", cell: (r) => ratio(r.benchmark_sharpe) },
  { id: "return", label: "A year", title: "Return a year", number: true, by: (r) => r.cagr, cell: (r) => pct(r.cagr) },
  { id: "fall", label: "Worst fall", number: true, by: (r) => r.max_drawdown, cell: (r) => pct(r.max_drawdown, 0) },
  { id: "sealed", label: "Latest data", className: wide, look: "whitespace-nowrap", cell: (r) => <Sealed holdout={r.holdout} /> },
  { id: "tested", label: "Tested", number: true, by: (r) => Date.parse(r.created_at), look: "whitespace-nowrap text-muted", cell: (r) => <Ago at={r.created_at} /> },
];

export function RunsTable({ runs, onCopy }: { runs: RunRow[]; onCopy: (id: string) => void }) {
  const router = useRouter();
  const open = (r: RunRow) => router.push(`/report?id=${r.id}`);
  return (
    <DataTable
      name="reports"
      rows={runs}
      columns={COLUMNS}
      rowKey={(r) => r.id}
      title={(r) => r.name}
      onOpen={open}
      onMenu={(e, r) =>
        showMenu(e, r.name, [
          { label: "Open", onSelect: () => open(r) },
          { label: "Start a space…", onSelect: () => router.push(`/report?id=${r.id}&ask=space`) },
          { label: "Edit a copy of the strategy…", onSelect: () => onCopy(r.id) },
        ])
      }
    />
  );
}
