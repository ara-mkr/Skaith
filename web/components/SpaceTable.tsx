"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { table } from "@/components/ui";
import { statusOf } from "@/components/ai-spaces/labels";
import type { AiSpaceRow, SpaceRow } from "@/lib/api";
import { cn, money, pct, pctChange, tone } from "@/lib/format";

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

interface Row {
  id: string;
  href: string;
  name: string;
  status: string;
  cls: string;
  money: string;
  real: boolean;
  value: number;
  day: number;
  total: number;
  below: number;
  limit: string;
  holding: string;
}

const own = (s: SpaceRow): Row => ({
  id: s.id,
  href: `/space?id=${s.id}`,
  name: s.name,
  status: STATUS[s.status].label,
  cls: STATUS[s.status].cls,
  money: VENUES[s.venue],
  real: s.venue === "broker_live",
  value: s.equity,
  day: s.day_return,
  total: s.total_return,
  below: s.drawdown,
  limit: `Stops at ${pct(s.limits.max_drawdown, 0)}`,
  holding: s.holdings.length ? s.holdings.map((h) => h.symbol).join(", ") : s.waiting_orders ? "Orders waiting" : "Cash",
});

const ai = (s: AiSpaceRow): Row => ({
  id: s.id,
  href: `/ai-space?id=${s.id}`,
  name: s.name,
  status: statusOf(s).text,
  cls: statusOf(s).cls,
  money: VENUES[s.venue],
  real: s.venue === "broker_live",
  value: s.value,
  day: s.day_return,
  total: s.total_return,
  below: s.peak > 0 ? s.value / s.peak - 1 : 0,
  limit: `Closes at ${money(s.floor_value)}`,
  holding: s.strategies.join(", ") || "No active strategies",
});

export function SpaceTable({ rows, aiRows = [] }: { rows: SpaceRow[]; aiRows?: AiSpaceRow[] }) {
  const router = useRouter();
  const all = [...aiRows.map(ai), ...rows.map(own)];
  // The same decimals all the way down the column.
  const cents = all.every((s) => s.value >= 10_000) ? 0 : 2;
  return (
    <table className={table.root}>
      <thead className={table.head}>
        <tr>
          <th>Space</th>
          <th>Status</th>
          <th className={wide}>Money</th>
          <th className="text-right">Value</th>
          <th className="text-right">Today</th>
          <th className="text-right">Since start</th>
          <th className={cn("text-right", wide)}>Below peak</th>
          <th className={wide}>Holding</th>
        </tr>
      </thead>
      <tbody>
        {all.map((s) => (
          <tr key={s.id} className={`${table.row} hover:bg-raised`} onClick={() => router.push(s.href)}>
            <td className="max-w-60 truncate font-semibold">
              <Link href={s.href} onClick={(e) => e.stopPropagation()} className="cursor-default">
                {s.name}
              </Link>
            </td>
            <td className={cn("whitespace-nowrap", s.cls)}>{s.status}</td>
            <td className={cn(wide, "whitespace-nowrap", s.real ? "font-medium text-warn" : "text-soft")}>{s.money}</td>
            <td className="text-right font-semibold">{money(s.value, cents)}</td>
            <td className={cn("text-right", tone(s.day))}>{pctChange(s.day, 2)}</td>
            <td className={cn("text-right", tone(s.total))}>{pctChange(s.total, 2)}</td>
            <td className={cn(wide, "text-right text-soft")} title={s.limit}>
              {pct(s.below)}
            </td>
            <td className={cn(wide, "max-w-52 truncate text-soft")}>{s.holding}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
