"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { Ago, GradeMark, SortHead, showMenu, table, useSort, type Column } from "@/components/ui";
import { type RunRow } from "@/lib/api";
import { cn, pct, ratio } from "@/lib/format";
import { gradeRank } from "./grade";
import { Sealed } from "./Sealed";

const wide = "hidden @3xl:table-cell";

const COLUMNS: Column<RunRow>[] = [
  { id: "name", label: "Strategy", by: (r) => r.name, className: "w-full" },
  { id: "evidence", label: "Evidence", by: (r) => gradeRank(r.grade) },
  { id: "checks", label: "Checks", title: "Checks passed", number: true, by: (r) => r.checks_passed / (r.checks_total || 1), className: wide },
  { id: "sharpe", label: "Sharpe", number: true, by: (r) => r.sharpe },
  { id: "benchmark", label: "Benchmark", title: "Sharpe of the benchmark", number: true, by: (r) => r.benchmark_sharpe, className: wide },
  { id: "return", label: "A year", title: "Return a year", number: true, by: (r) => r.cagr },
  { id: "fall", label: "Worst fall", number: true, by: (r) => r.max_drawdown },
  { id: "sealed", label: "Latest data", className: wide },
  { id: "tested", label: "Tested", number: true, by: (r) => Date.parse(r.created_at) },
];

export function RunsTable({ runs, onCopy }: { runs: RunRow[]; onCopy: (id: string) => void }) {
  const router = useRouter();
  const sort = useSort("reports", runs, COLUMNS);
  return (
    <table className={table.root}>
      <thead className={table.head}>
        <SortHead columns={COLUMNS} sort={sort} />
      </thead>
      <tbody>
        {sort.sorted.map((r) => (
          <tr key={r.id} className={`${table.row} hover:bg-raised`} onClick={() => router.push(`/report?id=${r.id}`)}
            onContextMenu={(e) =>
              showMenu(e, r.name, [
                { label: "Open", onSelect: () => router.push(`/report?id=${r.id}`) },
                { label: "Start a space…", onSelect: () => router.push(`/report?id=${r.id}&ask=space`) },
                { label: "Edit a copy of the strategy…", onSelect: () => onCopy(r.id) },
              ])
            }
          >
            <td className="max-w-0 truncate font-semibold" title={r.name}>
              <Link href={`/report?id=${r.id}`} onClick={(e) => e.stopPropagation()} className="cursor-default">
                {r.name}
              </Link>
            </td>
            <td>
              <GradeMark grade={r.grade} />
            </td>
            <td className={cn(wide, "text-right")}>
              {r.checks_passed}/{r.checks_total}
            </td>
            <td className="text-right font-semibold">{ratio(r.sharpe)}</td>
            <td className={cn(wide, "text-right text-muted")}>{ratio(r.benchmark_sharpe)}</td>
            <td className="text-right">{pct(r.cagr)}</td>
            <td className="text-right">{pct(r.max_drawdown, 0)}</td>
            <td className={cn(wide, "whitespace-nowrap")}>
              <Sealed holdout={r.holdout} />
            </td>
            <td className="text-right whitespace-nowrap text-muted">
              <Ago at={r.created_at} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
