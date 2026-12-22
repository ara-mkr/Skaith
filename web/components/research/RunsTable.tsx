"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { GradeMark, table } from "@/components/ui";
import { type RunRow } from "@/lib/api";
import { ago, pct, ratio } from "@/lib/format";

export function RunsTable({ runs }: { runs: RunRow[] }) {
  const router = useRouter();
  return (
    <div className={table.wrap}>
      <table className={table.root}>
        <thead className={table.head}>
          <tr>
            <th>Strategy</th>
            <th>Evidence</th>
            <th className="text-right">Checks</th>
            <th className="text-right">Sharpe</th>
            <th className="text-right">Benchmark</th>
            <th className="text-right">Return a year</th>
            <th className="text-right">Worst fall</th>
            <th>Sealed data</th>
            <th className="text-right">Tested</th>
          </tr>
        </thead>
        <tbody>
          {runs.map((r) => (
            <tr key={r.id} className={`${table.row} cursor-pointer hover:bg-panel`} onClick={() => router.push(`/report?id=${r.id}`)}>
              <td className="max-w-72 truncate font-medium">
                <Link href={`/report?id=${r.id}`} onClick={(e) => e.stopPropagation()}>
                  {r.name}
                </Link>
              </td>
              <td>
                <GradeMark grade={r.grade} />
              </td>
              <td className="text-right">
                {r.checks_passed}/{r.checks_total}
              </td>
              <td className="text-right font-semibold">{ratio(r.sharpe)}</td>
              <td className="text-right text-muted">{ratio(r.benchmark_sharpe)}</td>
              <td className="text-right">{pct(r.cagr)}</td>
              <td className="text-right">{pct(r.max_drawdown, 0)}</td>
              <td className={r.holdout === null ? "text-muted" : r.holdout ? "text-up" : "text-down"}>
                {r.holdout === null ? "Sealed" : r.holdout ? "Held up" : "Failed"}
              </td>
              <td className="text-right whitespace-nowrap text-muted">{ago(r.created_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
