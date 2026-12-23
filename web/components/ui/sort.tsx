"use client";

import { ChevronDown, ChevronUp } from "lucide-react";
import { useMemo } from "react";
import { cn } from "@/lib/format";
import { useLayout } from "@/lib/layout";

export interface Column<T> {
  id: string;
  label: string;
  /** What the column sorts by. Without it the column does not sort. Rows with null stay at the bottom. */
  by?: (row: T) => string | number | null;
  number?: boolean;
  className?: string;
  title?: string;
}

/** The rows in the chosen order. The choice is remembered under `name`; no choice keeps the order they came in. */
export function useSort<T>(name: string, rows: T[], columns: Column<T>[]) {
  // Kept as "column" for ascending and "-column" for descending.
  const [order, setOrder] = useLayout<string>(`sort.${name}`, "");
  const down = order.startsWith("-");
  const id = down ? order.slice(1) : order;
  const by = columns.find((c) => c.id === id)?.by;

  const sorted = useMemo(() => {
    if (!by) return rows;
    return [...rows].sort((a, b) => {
      const x = by(a);
      const y = by(b);
      if (x === null || y === null) return Number(x === null) - Number(y === null);
      const step = typeof x === "string" ? x.localeCompare(String(y)) : x - Number(y);
      return down ? -step : step;
    });
  }, [rows, by, down]);

  /** Numbers start with the largest, words with A. The third click goes back to the usual order. */
  const press = (c: Column<T>) => {
    const first = c.number ? `-${c.id}` : c.id;
    const second = c.number ? c.id : `-${c.id}`;
    setOrder(order === first ? second : order === second ? "" : first);
  };
  return { sorted, press, sortedBy: by ? id : "", down };
}

export function SortHead<T>({ columns, sort }: { columns: Column<T>[]; sort: Pick<ReturnType<typeof useSort<T>>, "press" | "sortedBy" | "down"> }) {
  const Arrow = sort.down ? ChevronDown : ChevronUp;
  return (
    <tr>
      {columns.map((c) => {
        const on = sort.sortedBy === c.id;
        return (
          <th key={c.id} title={c.title} aria-sort={on ? (sort.down ? "descending" : "ascending") : undefined} className={cn(c.number && "text-right", c.className)}>
            {c.by ? (
              <button type="button" onClick={() => sort.press(c)} className={cn("inline-flex h-7 items-center gap-1 hover:text-ink", on && "text-ink")}>
                {c.label}
                {on && <Arrow className="size-3" aria-hidden />}
              </button>
            ) : (
              c.label
            )}
          </th>
        );
      })}
    </tr>
  );
}
