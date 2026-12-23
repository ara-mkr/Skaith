"use client";

import { useRouter } from "next/navigation";
import { useMemo } from "react";
import { GradeMark, SortHead, showMenu, table, useSort, type Column } from "@/components/ui";
import type { CatalogItem } from "@/lib/api";
import { cn, pct, ratio } from "@/lib/format";
import { useMod } from "@/lib/shortcuts";
import { gradeRank } from "./grade";
import { HistoryLine, spanOf, years } from "./HistoryLine";
import { Sealed } from "./Sealed";

/** Columns that step aside when the pane is too narrow for all of them. */
const mid = "hidden @2xl:table-cell";
const wide = "hidden @4xl:table-cell";

export function StrategyTable({
  items,
  selected,
  onSelect,
  onOpen,
  onTest,
  onCopy,
}: {
  items: CatalogItem[];
  selected: string;
  onSelect: (id: string) => void;
  /** A click, as against moving through the rows. */
  onOpen: (id: string) => void;
  onTest: (item: CatalogItem) => void;
  onCopy: (item: CatalogItem) => void;
}) {
  const router = useRouter();
  const mod = useMod();
  const span = useMemo(() => spanOf(items.flatMap((s) => (s.latest_run ? [s.latest_run] : []))), [items]);
  const columns: Column<CatalogItem>[] = [
    { id: "name", label: "Strategy", by: (s) => s.spec.name },
    { id: "idea", label: "Idea", className: cn(wide, "w-full") },
    { id: "evidence", label: "Evidence", by: (s) => (s.latest_run ? gradeRank(s.latest_run.grade) : null) },
    { id: "sharpe", label: "Sharpe", number: true, by: (s) => s.latest_run?.sharpe ?? null },
    { id: "return", label: "A year", title: "Return a year", number: true, by: (s) => s.latest_run?.cagr ?? null },
    { id: "fall", label: "Worst fall", number: true, by: (s) => s.latest_run?.max_drawdown ?? null },
    { id: "sealed", label: "Latest data", className: mid },
    { id: "line", label: span ? years(span) : "History", title: "Growth, with the benchmark behind it", className: mid },
  ];
  const sort = useSort("strategies", items, columns);

  return (
    <table className={table.root}>
      <thead className={table.head}>
        <SortHead columns={columns} sort={sort} />
      </thead>
      <tbody>
        {sort.sorted.map((s) => {
          const r = s.latest_run;
          return (
            <tr key={s.id} aria-selected={s.id === selected} className={cn(table.row, "hover:bg-raised", s.id === selected && table.selected)} onClick={() => onOpen(s.id)}
              onContextMenu={(e) => {
                onSelect(s.id);
                showMenu(e, s.spec.name, [
                  { label: r ? "Test again" : "Test", hint: "↩", onSelect: () => onTest(s) },
                  { label: "Edit a copy…", hint: `${mod}D`, onSelect: () => onCopy(s) },
                  r && { label: "Open report", onSelect: () => router.push(`/report?id=${r.id}`) },
                ]);
              }}
            >
              <td className="font-semibold whitespace-nowrap">
                <button
                  type="button"
                  className="text-left"
                  onFocus={() => onSelect(s.id)}
                  onKeyDown={(e) => {
                    if (e.key !== "Enter") return;
                    e.preventDefault();
                    onTest(s);
                  }}
                >
                  {s.spec.name}
                </button>
              </td>
              <td className={cn(wide, "max-w-0 truncate text-soft")}>{s.spec.thesis}</td>
              <td>
                <GradeMark grade={r?.grade ?? ""} />
              </td>
              <td className="text-right font-semibold">{r && ratio(r.sharpe)}</td>
              <td className="text-right">{r && pct(r.cagr)}</td>
              <td className="text-right">{r && pct(r.max_drawdown, 0)}</td>
              <td className={cn(mid, "whitespace-nowrap")}>{r && <Sealed holdout={r.holdout} />}</td>
              <td className={mid}>{r && span && <HistoryLine run={r} span={span} />}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
