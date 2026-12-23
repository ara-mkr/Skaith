"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { SortHead, table, useSort, type Column } from "@/components/ui";
import type { SearchRow } from "@/lib/api";
import { ago, cn, moment, ratio } from "@/lib/format";

const COLUMNS: Column<SearchRow>[] = [
  { id: "result", label: "Result", by: (s) => (s.met_goal ? 0 : 1) },
  { id: "symbols", label: "Symbols", className: "w-full" },
  { id: "ideas", label: "Ideas tried", number: true, by: (s) => s.attempts },
  { id: "goal", label: "Goal", title: "The Sharpe it had to reach", number: true, by: (s) => s.goal.min_sharpe },
  { id: "luck", label: "Luck alone", title: "The Sharpe that luck would reach over this many ideas", number: true, by: (s) => s.luck_sharpe },
  { id: "ran", label: "Ran", number: true, by: (s) => Date.parse(s.created_at) },
];

export function SearchesTable({ searches }: { searches: SearchRow[] }) {
  const router = useRouter();
  const sort = useSort("searches", searches, COLUMNS);
  return (
    <table className={table.root}>
      <thead className={table.head}>
        <SortHead columns={COLUMNS} sort={sort} />
      </thead>
      <tbody>
        {sort.sorted.map((s) => (
          <tr key={s.id} className={cn(table.row, "hover:bg-raised")} onClick={() => router.push(`/search?id=${s.id}`)}>
            <td className="font-semibold whitespace-nowrap">
              <Link href={`/search?id=${s.id}`} onClick={(e) => e.stopPropagation()} className="cursor-default">
                {s.met_goal ? "Found a candidate" : "Nothing good enough"}
              </Link>
            </td>
            <td className="max-w-0 truncate text-soft" title={s.symbols.join(", ")}>
              {s.symbols.join(", ")}
            </td>
            <td className="text-right">{s.attempts}</td>
            <td className="text-right">{ratio(s.goal.min_sharpe)}</td>
            <td className="text-right">{ratio(s.luck_sharpe)}</td>
            <td className="text-right whitespace-nowrap text-muted" title={moment(s.created_at)}>
              {ago(s.created_at)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
