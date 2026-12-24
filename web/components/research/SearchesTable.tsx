"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { Ago, DataTable, type DataColumn } from "@/components/ui";
import type { SearchRow } from "@/lib/api";
import { ratio } from "@/lib/format";

const result = (s: SearchRow) => (s.met_goal ? "Found a candidate" : "No candidate found");

const COLUMNS: DataColumn<SearchRow>[] = [
  {
    id: "result",
    label: "Result",
    by: (s) => (s.met_goal ? 0 : 1),
    look: "font-semibold whitespace-nowrap",
    cell: (s) => (
      <Link href={`/search?id=${s.id}`} onClick={(e) => e.stopPropagation()} className="cursor-default">
        {result(s)}
      </Link>
    ),
  },
  { id: "symbols", label: "Symbols", className: "w-full", look: "max-w-0 truncate text-soft", tip: (s) => s.symbols.join(", "), cell: (s) => s.symbols.join(", ") },
  { id: "ideas", label: "Ideas tried", number: true, by: (s) => s.attempts, cell: (s) => s.attempts },
  { id: "goal", label: "Goal", title: "The Sharpe it had to reach", number: true, by: (s) => s.goal.min_sharpe, cell: (s) => ratio(s.goal.min_sharpe) },
  { id: "luck", label: "Luck alone", title: "The Sharpe that luck would reach over this many ideas", number: true, by: (s) => s.luck_sharpe, cell: (s) => ratio(s.luck_sharpe) },
  { id: "ran", label: "Ran", number: true, by: (s) => Date.parse(s.created_at), look: "whitespace-nowrap text-muted", cell: (s) => <Ago at={s.created_at} /> },
];

export function SearchesTable({ searches }: { searches: SearchRow[] }) {
  const router = useRouter();
  return <DataTable name="searches" rows={searches} columns={COLUMNS} rowKey={(s) => s.id} title={result} onOpen={(s) => router.push(`/search?id=${s.id}`)} />;
}
