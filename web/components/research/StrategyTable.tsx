"use client";

import { useRouter } from "next/navigation";
import { useMemo } from "react";
import { DataTable, GradeMark, showMenu, type DataColumn } from "@/components/ui";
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
  const columns: DataColumn<CatalogItem>[] = [
    {
      id: "name",
      label: "Strategy",
      by: (s) => s.spec.name,
      look: "font-semibold whitespace-nowrap",
      cell: (s) => (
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
      ),
    },
    { id: "idea", label: "Idea", className: cn(wide, "w-full"), look: "max-w-0 truncate text-soft", cell: (s) => s.spec.thesis },
    { id: "evidence", label: "Evidence", by: (s) => (s.latest_run ? gradeRank(s.latest_run.grade) : null), cell: (s) => <GradeMark grade={s.latest_run?.grade ?? ""} /> },
    { id: "sharpe", label: "Sharpe", number: true, by: (s) => s.latest_run?.sharpe ?? null, look: "font-semibold", cell: (s) => s.latest_run && ratio(s.latest_run.sharpe) },
    { id: "return", label: "A year", title: "Return a year", number: true, by: (s) => s.latest_run?.cagr ?? null, cell: (s) => s.latest_run && pct(s.latest_run.cagr) },
    { id: "fall", label: "Worst fall", number: true, by: (s) => s.latest_run?.max_drawdown ?? null, cell: (s) => s.latest_run && pct(s.latest_run.max_drawdown, 0) },
    { id: "sealed", label: "Latest data", className: mid, look: "whitespace-nowrap", cell: (s) => s.latest_run && <Sealed holdout={s.latest_run.holdout} /> },
    { id: "line", label: span ? years(span) : "History", title: "Growth, with the benchmark behind it", className: mid, cell: (s) => s.latest_run && span && <HistoryLine run={s.latest_run} span={span} /> },
  ];

  return (
    <DataTable
      name="strategies"
      rows={items}
      columns={columns}
      rowKey={(s) => s.id}
      title={(s) => s.spec.name}
      selected={(s) => s.id === selected}
      onOpen={(s) => onOpen(s.id)}
      onMenu={(e, s) => {
        const r = s.latest_run;
        onSelect(s.id);
        showMenu(e, s.spec.name, [
          { label: r ? "Test again" : "Test", hint: "↩", onSelect: () => onTest(s) },
          { label: "Edit a copy…", hint: `${mod}D`, onSelect: () => onCopy(s) },
          r && { label: "Open report", onSelect: () => router.push(`/report?id=${r.id}`) },
        ]);
      }}
    />
  );
}
