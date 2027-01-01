"use client";

import { useMemo, useState } from "react";
import { ErrorNote, Flash, SortHead, useSort, type Column } from "@/components/ui";
import type { WatchRow } from "@/lib/api";
import { cn, pctChange, price, tone } from "@/lib/format";
import type { Loaded } from "@/lib/hooks";
import { useLayout } from "@/lib/layout";

const COLUMNS: Column<WatchRow>[] = [
  { id: "symbol", label: "Symbol", by: (w) => w.symbol },
  { id: "name", label: "", className: "w-full" },
  { id: "last", label: "Last", number: true, by: (w) => w.last ?? null },
  { id: "change", label: "Change", number: true, by: (w) => w.change_pct ?? null },
];

/** Prices at a glance. Rows can be dragged into any order, or moved with Option and the arrow keys. */
export function Watchlist({ watch, current, onPick }: { watch: Loaded<{ items: WatchRow[] }>; current: string; onPick: (symbol: string) => void }) {
  // Symbols in the person's own order, kept as one string. New ones join at the end.
  const [order, setOrder] = useLayout<string>("watch.order", "");
  const [dragged, setDragged] = useState("");
  const [over, setOver] = useState("");
  const rows = useMemo(() => {
    const place = order.split(",");
    const at = (w: WatchRow) => (place.includes(w.symbol) ? place.indexOf(w.symbol) : place.length);
    return [...(watch.data?.items ?? [])].sort((a, b) => at(a) - at(b));
  }, [watch.data, order]);
  const sort = useSort("watchlist", rows, COLUMNS);
  const movable = !sort.sortedBy;

  /** Puts one symbol where another is now. */
  const move = (symbol: string, target: string) => {
    const names = rows.map((r) => r.symbol);
    const to = names.indexOf(target);
    if (symbol === target || to < 0) return;
    const rest = names.filter((n) => n !== symbol);
    rest.splice(to, 0, symbol);
    setOrder(rest.join());
  };

  return (
    <>
      {watch.error && (
        <div className="p-3">
          <ErrorNote retry={watch.reload}>{watch.error}</ErrorNote>
        </div>
      )}
      <div className="@container">
      <table className="w-full text-left leading-[18px]">
        <thead className="text-meta text-muted select-none [&_th]:sticky [&_th]:top-0 [&_th]:z-10 [&_th]:h-7 [&_th]:bg-ground [&_th]:px-2 [&_th]:font-medium [&_th]:shadow-[inset_0_-1px_0_var(--line)] [&_th:first-child]:pl-4 [&_th:last-child]:pr-4">
          <SortHead columns={COLUMNS} sort={sort} />
        </thead>
        <tbody className="[&_td]:h-8 [&_td]:px-2 [&_td:first-child]:pl-4 [&_td:last-child]:pr-4">
          {!watch.data &&
            !watch.error &&
            Array.from({ length: 12 }, (_, i) => (
              <tr key={i} aria-hidden className="skeleton-in border-b border-line">
                <td>
                  <span className="block h-3 w-10 rounded bg-raised" />
                </td>
                <td />
                <td>
                  <span className="ml-auto block h-3 w-12 rounded bg-raised" />
                </td>
                <td>
                  <span className="ml-auto block h-3 w-10 rounded bg-raised" />
                </td>
              </tr>
            ))}
          {sort.sorted.map((w) => (
            <tr
              key={w.symbol}
              draggable={movable}
              onClick={() => onPick(w.symbol)}
              onDragStart={(e) => {
                e.dataTransfer.effectAllowed = "move";
                e.dataTransfer.setData("text/plain", w.symbol);
                setDragged(w.symbol);
              }}
              onDragOver={(e) => {
                if (!dragged) return;
                e.preventDefault();
                setOver(w.symbol);
              }}
              onDrop={(e) => {
                e.preventDefault();
                move(dragged, w.symbol);
              }}
              onDragEnd={() => {
                setDragged("");
                setOver("");
              }}
              className={cn(
                "border-b border-line hover:bg-raised",
                w.symbol === current && "bg-raised",
                dragged === w.symbol && "opacity-45",
                dragged && over === w.symbol && dragged !== w.symbol && "outline outline-1 -outline-offset-1 outline-ink",
              )}
            >
              <td className="font-medium whitespace-nowrap">
                <button
                  type="button"
                  aria-current={w.symbol === current || undefined}
                  onKeyDown={(e) => {
                    const step = { ArrowUp: -1, ArrowDown: 1 }[e.key];
                    if (!step || !e.altKey || !movable) return;
                    e.preventDefault();
                    const next = rows[rows.findIndex((r) => r.symbol === w.symbol) + step];
                    if (next) move(w.symbol, next.symbol);
                  }}
                >
                  {w.symbol}
                </button>
              </td>
              {/* Next to the symbol only once the pane is wide enough to read it. */}
              <td className="w-full max-w-0 truncate text-muted" title={w.name}>
                <span className="hidden @min-[380px]:inline">{w.name}</span>
              </td>
              {w.available && w.last !== undefined ? (
                <>
                  <td className="text-right">
                    <Flash value={w.last}>{price(w.last)}</Flash>
                  </td>
                  <td className={cn("text-right", tone(w.change_pct ?? 0))}>{pctChange((w.change_pct ?? 0) / 100, 2)}</td>
                </>
              ) : (
                <td colSpan={2} className="text-right whitespace-nowrap text-muted">
                  No price
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
      </div>
    </>
  );
}
