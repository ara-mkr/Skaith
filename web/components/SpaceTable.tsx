"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { Spark } from "@/components/charts";
import { table } from "@/components/ui";
import type { SpaceRow } from "@/lib/api";
import { cn, money, pct, pctChange, tone } from "@/lib/format";

export const STATUS: Record<SpaceRow["status"], { label: string; cls: string }> = {
  running: { label: "Trading", cls: "dot text-soft [--dot:var(--brand)]" },
  paused: { label: "Paused", cls: "dot text-muted" },
  halted: { label: "Stopped itself", cls: "dot text-down [--dot:var(--down)]" },
};
export const VENUES: Record<SpaceRow["venue"], string> = {
  simulated: "Simulated",
  broker_paper: "Broker paper",
  broker_live: "Real money",
};

export function SpaceTable({ rows }: { rows: SpaceRow[] }) {
  const router = useRouter();
  // The same decimals all the way down the column.
  const cents = rows.every((s) => s.equity >= 10_000) ? 0 : 2;
  return (
    <div className={table.wrap}>
      <table className={table.root}>
        <thead className={table.head}>
          <tr>
            <th>Space</th>
            <th>Status</th>
            <th>Money</th>
            <th className="text-right">Value</th>
            <th className="text-right">Today</th>
            <th className="text-right">Since start</th>
            <th className="text-right">Below peak</th>
            <th>Holding</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {rows.map((s) => (
            <tr key={s.id} className={`${table.row} hover:bg-raised`} onClick={() => router.push(`/space?id=${s.id}`)}>
              <td className="max-w-60 truncate font-medium">
                <Link href={`/space?id=${s.id}`} onClick={(e) => e.stopPropagation()}>
                  {s.name}
                </Link>
              </td>
              <td className={cn("whitespace-nowrap", STATUS[s.status].cls)}>{STATUS[s.status].label}</td>
              <td className={s.venue === "broker_live" ? "font-medium text-down" : "text-soft"}>{VENUES[s.venue]}</td>
              <td className="text-right font-semibold">{money(s.equity, cents)}</td>
              <td className={cn("text-right", tone(s.day_return))}>{pctChange(s.day_return, 2)}</td>
              <td className={cn("text-right", tone(s.total_return))}>{pctChange(s.total_return, 2)}</td>
              <td className="text-right text-soft" title={`Stops at ${pct(s.limits.max_drawdown, 0)}`}>
                {pct(s.drawdown)}
              </td>
              <td className="max-w-52 truncate text-soft">
                {s.holdings.length ? s.holdings.map((h) => h.symbol).join(", ") : s.waiting_orders ? "Orders waiting" : "Cash"}
              </td>
              <td>
                <Spark values={s.spark} className="h-5 w-20" tint={s.total_return >= 0 ? "var(--up)" : "var(--down)"} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
