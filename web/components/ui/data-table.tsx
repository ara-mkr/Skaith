"use client";

import { useRef, useState, type ReactNode } from "react";
import { ChevronDown, ChevronUp } from "lucide-react";
import { Dialog } from "./dialog";
import { Facts } from "./page";
import { showMenu } from "./context-menu";
import { useSort, type Column } from "./sort";
import { table } from "./table";
import { NARROWEST, arrange, readColumns, type Saved } from "@/lib/columns";
import { cn } from "@/lib/format";
import { useLayout } from "@/lib/layout";

/** One column of a list whose columns can be moved, resized and hidden. */
export interface DataColumn<T> extends Column<T> {
  cell: (row: T) => ReactNode;
  /** Classes for the cell alone, for this row. `className` is for the whole column, heading included. */
  look?: string | ((row: T) => string);
  tip?: (row: T) => string;
  /** The cell in the pinned last row. */
  total?: ReactNode;
}

export function DataTable<T>({
  name,
  rows,
  columns,
  rowKey,
  onOpen,
  onMenu,
  selected,
  title,
  wholeRow = true,
}: {
  /** Remembers sorting and columns under this name. */
  name: string;
  rows: T[];
  columns: DataColumn<T>[];
  rowKey: (row: T) => string;
  onOpen?: (row: T) => void;
  onMenu?: (e: React.MouseEvent<HTMLElement>, row: T) => void;
  selected?: (row: T) => boolean;
  /** Names a row in its preview. */
  title: (row: T) => string;
  /** Whether a click anywhere on the row opens it. */
  wholeRow?: boolean;
}) {
  const sort = useSort(name, rows, columns);
  const [text, setText] = useLayout<string>(`columns.${name}`, "");
  const saved = readColumns(text);
  const save = (next: Partial<Saved>) => setText(JSON.stringify({ ...saved, ...next }));
  const ordered = arrange(columns, saved.order);
  const shown = ordered.filter((c, i) => i === 0 || !saved.hidden.includes(c.id));

  const [preview, setPreview] = useState<string | null>(null);
  const looked = preview === null ? undefined : sort.sorted.find((r) => rowKey(r) === preview);
  const step = (by: number) => {
    const at = sort.sorted.findIndex((r) => rowKey(r) === preview);
    const next = sort.sorted[at + by];
    if (next) setPreview(rowKey(next));
  };

  // A heading being dragged, and the one it would land before ("" is the end).
  const [drag, setDrag] = useState<{ id: string; before: string | null } | null>(null);
  const moved = useRef(false);

  function place(id: string, before: string) {
    const names = ordered.slice(1).map((c) => c.id).filter((n) => n !== id);
    names.splice(before ? names.indexOf(before) : names.length, 0, id);
    save({ order: names });
  }
  function nudge(id: string, by: number) {
    const names = shown.slice(1).map((c) => c.id);
    const at = names.indexOf(id);
    if (by < 0) place(id, names[at - 1]);
    else place(id, names[at + 2] ?? "");
  }

  function resize(e: React.PointerEvent<HTMLElement>, id: string) {
    e.preventDefault();
    e.stopPropagation();
    const head = e.currentTarget.closest("th");
    if (!head) return;
    const from = { x: e.clientX, width: head.getBoundingClientRect().width };
    const move = (p: PointerEvent) => save({ width: { ...saved.width, [id]: Math.max(NARROWEST, Math.round(from.width + p.clientX - from.x)) } });
    follow(move, () => {});
  }

  function grab(e: React.PointerEvent<HTMLElement>, id: string) {
    moved.current = false;
    if (e.button || id === columns[0].id) return;
    const head = e.currentTarget;
    const from = e.clientX;
    let target: string | null = null;
    const move = (p: PointerEvent) => {
      if (!moved.current && Math.abs(p.clientX - from) < 5) return;
      moved.current = true;
      const heads = [...(head.parentElement?.querySelectorAll<HTMLElement>("th[data-column]") ?? [])].slice(1).filter((h) => h.offsetWidth);
      const next = heads.find((h) => {
        const r = h.getBoundingClientRect();
        return p.clientX < r.left + r.width / 2;
      });
      target = next?.dataset.column ?? "";
      setDrag({ id, before: target });
    };
    follow(move, () => {
      if (target !== null && target !== id) place(id, target);
      setDrag(null);
      // The click that ends a drag comes right after this, and must not sort.
      setTimeout(() => (moved.current = false));
    });
  }

  const menu = (e: React.MouseEvent<HTMLElement>, c: DataColumn<T>) => {
    const at = shown.indexOf(c);
    showMenu(e, "Columns", [
      at > 1 && { label: "Move left", onSelect: () => nudge(c.id, -1) },
      at > 0 && at < shown.length - 1 && { label: "Move right", onSelect: () => nudge(c.id, 1) },
      at > 0 && { label: `Hide ${c.label}`, onSelect: () => save({ hidden: [...saved.hidden, c.id] }) },
      ...ordered.filter((o) => !shown.includes(o)).map((o) => ({ label: `Show ${o.label}`, onSelect: () => save({ hidden: saved.hidden.filter((h) => h !== o.id) }) })),
      !!text && { label: "Reset columns", onSelect: () => setText("") },
    ]);
  };

  const sized = (id: string) => {
    const w = saved.width[id];
    return w ? { width: w, minWidth: w, maxWidth: w } : undefined;
  };
  const Arrow = sort.down ? ChevronDown : ChevronUp;
  const marked = (id: string, last: boolean) => !!drag && drag.id !== id && (drag.before === id ? "shadow-[inset_2px_0_0_var(--ink)]!" : drag.before === "" && last ? "shadow-[inset_-2px_0_0_var(--ink)]!" : false);
  const totals = shown.some((c) => c.total !== undefined);

  return (
    <>
      <table className={table.root}>
        <thead className={table.head}>
          <tr>
            {shown.map((c, i) => {
              const on = sort.sortedBy === c.id;
              return (
                <th
                  key={c.id}
                  data-column={c.id}
                  title={c.title}
                  aria-sort={on ? (sort.down ? "descending" : "ascending") : undefined}
                  style={sized(c.id)}
                  onPointerDown={(e) => grab(e, c.id)}
                  onContextMenu={(e) => menu(e, c)}
                  className={cn("group/head", c.number && "text-right", c.className, drag?.id === c.id && "opacity-45", marked(c.id, i === shown.length - 1))}
                >
                  {c.by ? (
                    <button
                      type="button"
                      onClick={() => {
                        if (!moved.current) sort.press(c);
                      }}
                      className={cn("inline-flex h-7 max-w-full items-center gap-1 hover:text-ink", on && "text-ink")}
                    >
                      <span className="truncate">{c.label}</span>
                      {on && <Arrow className="size-3 shrink-0" aria-hidden />}
                    </button>
                  ) : (
                    c.label
                  )}
                  <span
                    aria-hidden
                    title="Drag to resize. Double-click for the usual width"
                    onPointerDown={(e) => resize(e, c.id)}
                    onDoubleClick={() => save({ width: Object.fromEntries(Object.entries(saved.width).filter(([id]) => id !== c.id)) })}
                    className="absolute inset-y-0 right-0 w-2 cursor-col-resize touch-none border-r border-transparent group-hover/head:border-line-strong hover:border-ink!"
                  />
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {sort.sorted.map((r) => {
            const on = selected?.(r);
            return (
              <tr
                key={rowKey(r)}
                aria-selected={selected ? !!on : undefined}
                className={cn(table.row, "hover:bg-raised", on && table.selected)}
                onClick={wholeRow && onOpen ? () => onOpen(r) : undefined}
                onContextMenu={onMenu && ((e) => onMenu(e, r))}
                onKeyDown={(e) => {
                  if (e.key !== " " || e.metaKey || e.ctrlKey || e.altKey) return;
                  // Space would otherwise press the button that names the row, or scroll.
                  e.preventDefault();
                  setPreview(rowKey(r));
                }}
              >
                {shown.map((c) => (
                  <td
                    key={c.id}
                    title={c.tip?.(r)}
                    style={sized(c.id)}
                    className={cn(c.number && "text-right", c.className, typeof c.look === "function" ? c.look(r) : c.look, !!saved.width[c.id] && "truncate")}
                  >
                    {c.cell(r)}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
        {totals && (
          <tfoot className={table.foot}>
            <tr>
              {shown.map((c) => (
                <td key={c.id} className={cn(c.number && "text-right", c.className)}>
                  {c.total}
                </td>
              ))}
            </tr>
          </tfoot>
        )}
      </table>
      {looked && (
        <Dialog still title={title(looked)} onClose={() => setPreview(null)}>
          <div
            onKeyDown={(e) => {
              const by = { ArrowDown: 1, j: 1, ArrowUp: -1, k: -1 }[e.key];
              if (by) step(by);
              else if (e.key === " ") setPreview(null);
              else if (e.key === "Enter" && onOpen) {
                setPreview(null);
                onOpen(looked);
              } else return;
              e.preventDefault();
              e.stopPropagation();
            }}
            tabIndex={-1}
            data-autofocus
            // The dialog around it already shows where the keyboard is.
            style={{ outline: "none" }}
          >
            <Facts rows={ordered.slice(1).map((c) => [c.label, <span key={c.id}>{c.cell(looked)}</span>])} />
            <p className="mt-4 text-meta text-muted">{onOpen ? "↩ opens it. " : ""}↑ and ↓ show the next one. Space closes this.</p>
          </div>
        </Dialog>
      )}
    </>
  );
}

/** Follow the pointer until it lets go, wherever it goes meanwhile. */
function follow(move: (e: PointerEvent) => void, done: () => void) {
  const end = () => {
    window.removeEventListener("pointermove", move);
    window.removeEventListener("pointerup", end);
    window.removeEventListener("pointercancel", end);
    done();
  };
  window.addEventListener("pointermove", move);
  window.addEventListener("pointerup", end);
  window.addEventListener("pointercancel", end);
}
