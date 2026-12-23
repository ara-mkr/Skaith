"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo } from "react";
import { Flash, SortHead, table, useSort, type Column } from "@/components/ui";
import { statusOf, teamName } from "@/components/ai-spaces/labels";
import { useSpaceMenu, type SpaceRef } from "@/components/useSpaceMenu";
import type { AiSpaceRow, SpaceRow } from "@/lib/api";
import { cn, money, pct, pctChange, toneOfPct } from "@/lib/format";

export const STATUS: Record<SpaceRow["status"], { label: string; cls: string }> = {
  running: { label: "Trading", cls: "dot text-soft [--dot:var(--brand)]" },
  paused: { label: "Paused", cls: "dot text-muted" },
  halted: { label: "Stopped at its limit", cls: "dot text-down [--dot:var(--down)]" },
};
export const VENUES: Record<SpaceRow["venue"], string> = {
  simulated: "Simulated",
  broker_paper: "Broker paper",
  broker_live: "Real money",
};

/** Columns that step aside when the pane is too narrow for all of them. */
const wide = "hidden @3xl:table-cell";
const wider = "hidden @5xl:table-cell";

interface Row {
  id: string;
  href: string;
  name: string;
  /** For the row's own menu. */
  ref: SpaceRef;
  /** The models behind an AI space. A strategy space follows fixed rules. */
  by: string;
  status: string;
  cls: string;
  money: string;
  real: boolean;
  value: number;
  day: number;
  total: number;
  /** How much of the loss limit is used up, from 0 to 1, and that in words. */
  used: number;
  limit: string;
  holding: string;
}

const own = (s: SpaceRow): Row => ({
  id: s.id,
  href: `/space?id=${s.id}`,
  name: s.name,
  by: "Strategy",
  ref: {
    id: s.id,
    href: `/space?id=${s.id}`,
    name: s.name,
    ai: false,
    state: s.status === "running" ? "running" : s.status === "paused" ? "paused" : "other",
    real: s.venue === "broker_live",
    invested: s.holdings.length > 0,
    value: s.equity,
  },
  status: STATUS[s.status].label,
  cls: STATUS[s.status].cls,
  money: VENUES[s.venue],
  real: s.venue === "broker_live",
  value: s.equity,
  day: s.day_return,
  total: s.total_return,
  used: s.limits.max_drawdown ? -s.drawdown / s.limits.max_drawdown : 0,
  limit: `${pct(Math.abs(s.drawdown))} below its peak. Stops at ${pct(s.limits.max_drawdown, 0)}.`,
  holding: s.holdings.length ? s.holdings.map((h) => h.symbol).join(", ") : s.waiting_orders ? "Orders waiting" : "Cash",
});

const ai = (s: AiSpaceRow): Row => ({
  id: s.id,
  href: `/ai-space?id=${s.id}`,
  name: s.name,
  by: teamName(s.team),
  ref: {
    id: s.id,
    href: `/ai-space?id=${s.id}`,
    name: s.name,
    ai: true,
    state: s.status === "alive" ? "running" : s.status === "paused" ? "paused" : "other",
    real: s.venue === "broker_live",
    invested: s.invested > 0,
    value: s.value,
  },
  status: statusOf(s).text,
  cls: statusOf(s).cls,
  money: VENUES[s.venue],
  real: s.venue === "broker_live",
  value: s.value,
  day: s.day_return,
  total: s.total_return,
  used: s.capital > s.floor_value ? (s.capital - s.value) / (s.capital - s.floor_value) : 0,
  limit: `Closes at ${money(s.floor_value)}.`,
  holding: s.strategies.join(", ") || "No active strategies",
});

/** The way to the loss limit, as a bar. */
function Limit({ used, title }: { used: number; title: string }) {
  const share = Math.min(1, Math.max(0, used));
  return (
    <span title={`${title} ${pct(share, 0)} of the limit is used.`} className="flex items-center justify-end gap-2">
      <span role="meter" aria-label="Loss limit used" aria-valuenow={Math.round(share * 100)} aria-valuemin={0} aria-valuemax={100} className="h-1 w-16 bg-line-strong">
        <span className={cn("block h-1", share > 0.8 ? "bg-down" : share > 0.5 ? "bg-warn" : "bg-soft")} style={{ width: `${share * 100}%` }} />
      </span>
      <span className="w-8 text-right">{pct(share, 0)}</span>
    </span>
  );
}

const COLUMNS: Column<Row>[] = [
  { id: "name", label: "Space", by: (s) => s.name },
  { id: "status", label: "Status", by: (s) => s.status },
  { id: "by", label: "Run by", by: (s) => s.by, className: wider },
  { id: "money", label: "Money", by: (s) => s.money, className: wide },
  { id: "value", label: "Value", number: true, by: (s) => s.value },
  { id: "day", label: "Today", number: true, by: (s) => s.day },
  { id: "total", label: "Since start", number: true, by: (s) => s.total },
  { id: "limit", label: "Loss limit used", number: true, by: (s) => s.used, className: wide },
  { id: "holding", label: "Holding", className: cn(wide, "w-full") },
];

export function SpaceTable({ rows, aiRows = [] }: { rows: SpaceRow[]; aiRows?: AiSpaceRow[] }) {
  const router = useRouter();
  const menu = useSpaceMenu();
  const all = useMemo(() => [...aiRows.map(ai), ...rows.map(own)], [aiRows, rows]);
  const sort = useSort("spaces", all, COLUMNS);
  // The same decimals all the way down the column.
  const cents = all.every((s) => s.value >= 10_000) ? 0 : 2;
  return (
    <table className={table.root}>
      <thead className={table.head}>
        <SortHead columns={COLUMNS} sort={sort} />
      </thead>
      <tbody>
        {sort.sorted.map((s) => (
          <tr key={s.id} className={`${table.row} hover:bg-raised`} onClick={() => router.push(s.href)} onContextMenu={(e) => menu(e, s.ref)}>
            <td className="max-w-60 truncate font-semibold">
              <Link href={s.href} onClick={(e) => e.stopPropagation()} className="cursor-default">
                {s.name}
              </Link>
            </td>
            <td className={cn("whitespace-nowrap", s.cls)}>{s.status}</td>
            <td className={cn(wider, "max-w-48 truncate text-soft")} title={s.by}>
              {s.by}
            </td>
            <td className={cn(wide, "whitespace-nowrap", s.real ? "font-medium text-warn" : "text-soft")}>{s.money}</td>
            <td className="text-right font-semibold">
              <Flash value={s.value}>{money(s.value, cents)}</Flash>
            </td>
            <td className={cn("text-right", toneOfPct(s.day))}>{pctChange(s.day, 2)}</td>
            <td className={cn("text-right", toneOfPct(s.total))}>{pctChange(s.total, 2)}</td>
            <td className={wide}>
              <Limit used={s.used} title={s.limit} />
            </td>
            <td className={cn(wide, "max-w-0 truncate text-soft")} title={s.holding}>
              {s.holding}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
