"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo } from "react";
import { DataTable, Flash, type DataColumn } from "@/components/ui";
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
  limit: `${s.limits_own_trades ? "Its own trades are " : ""}${pct(Math.abs(s.drawdown))} below ${s.limits_own_trades ? "their" : "its"} peak. Stops at ${pct(s.limits.max_drawdown, 0)}.`,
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
    real: false,
    invested: s.invested > 0,
    value: s.value,
  },
  status: statusOf(s).text,
  cls: statusOf(s).cls,
  money: "Simulated",
  real: false,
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

/** The same decimals all the way down the value column. */
const columns = (cents: number): DataColumn<Row>[] => [
  {
    id: "name",
    label: "Space",
    by: (s) => s.name,
    look: "max-w-60 truncate font-semibold",
    cell: (s) => (
      <Link href={s.href} onClick={(e) => e.stopPropagation()} className="cursor-default">
        {s.name}
      </Link>
    ),
  },
  { id: "status", label: "Status", by: (s) => s.status, look: "whitespace-nowrap", cell: (s) => <span className={s.cls}>{s.status}</span> },
  { id: "by", label: "Run by", by: (s) => s.by, className: wider, look: "max-w-48 truncate text-soft", tip: (s) => s.by, cell: (s) => s.by },
  { id: "money", label: "Money", by: (s) => s.money, className: wide, look: (s) => cn("whitespace-nowrap", s.real ? "font-medium text-warn" : "text-soft"), cell: (s) => s.money },
  { id: "value", label: "Value", number: true, by: (s) => s.value, look: "font-semibold", cell: (s) => <Flash value={s.value}>{money(s.value, cents)}</Flash> },
  { id: "day", label: "Today", number: true, by: (s) => s.day, cell: (s) => <span className={toneOfPct(s.day)}>{pctChange(s.day, 2)}</span> },
  { id: "total", label: "Since start", number: true, by: (s) => s.total, cell: (s) => <span className={toneOfPct(s.total)}>{pctChange(s.total, 2)}</span> },
  { id: "limit", label: "Loss limit used", number: true, by: (s) => s.used, className: wide, cell: (s) => <Limit used={s.used} title={s.limit} /> },
  { id: "holding", label: "Holding", className: cn(wide, "w-full"), look: "max-w-0 truncate text-soft", tip: (s) => s.holding, cell: (s) => s.holding },
];

export function SpaceTable({ rows, aiRows = [] }: { rows: SpaceRow[]; aiRows?: AiSpaceRow[] }) {
  const router = useRouter();
  const menu = useSpaceMenu();
  const all = useMemo(() => [...aiRows.map(ai), ...rows.map(own)], [aiRows, rows]);
  const cents = all.every((s) => s.value >= 10_000) ? 0 : 2;
  return <DataTable name="spaces" rows={all} columns={columns(cents)} rowKey={(s) => s.id} title={(s) => s.name} onOpen={(s) => router.push(s.href)} onMenu={(e, s) => menu(e, s.ref)} />;
}
