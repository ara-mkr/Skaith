"use client";

import { cn } from "@/lib/format";

export function BarList({ rows, format }: { rows: { label: string; value: number; base?: boolean }[]; format: (v: number) => string }) {
  const top = Math.max(0.01, ...rows.map((r) => Math.abs(r.value)));
  return (
    <ul className="space-y-1.5 text-[13.5px]">
      {rows.map((r) => (
        <li key={r.label} className="grid grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_3.5rem] items-center gap-3">
          <span className={cn("truncate", r.base ? "text-ink" : "text-soft")} title={r.label}>
            {r.label}
          </span>
          <span className="h-2 rounded-[2px]" style={{ width: `${(Math.abs(r.value) / top) * 100}%`, background: r.value < 0 ? "var(--down)" : r.base ? "var(--strategy)" : "var(--line-strong)" }} />
          <span className="text-right font-semibold">{format(r.value)}</span>
        </li>
      ))}
    </ul>
  );
}
