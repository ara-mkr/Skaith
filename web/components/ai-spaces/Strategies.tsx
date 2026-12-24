"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { Ago, table } from "@/components/ui";
import type { AiSpace } from "@/lib/api";
import { cn, money, moneyChange, pct, pctChange, tone, toneOfPct } from "@/lib/format";
import { authorName, sleeveMarket } from "./labels";

const wide = "hidden @4xl:table-cell";

/** The strategies it runs now, each with its own share of the money and its own loss limit. */
export function Strategies({ s }: { s: AiSpace }) {
  const router = useRouter();
  if (!s.sleeves.length && !s.plan.length) return <p className="px-6 py-4 text-soft">No active strategies. All {money(s.cash)} is in cash.</p>;
  return (
    <table className={table.root}>
      <thead className={table.head}>
        <tr>
          <th className="w-full">Strategy</th>
          <th className={wide}>Written by</th>
          <th className={wide}>Market</th>
          <th>Holding</th>
          <th className="text-right">Value</th>
          <th className="text-right">Since start</th>
          <th className={cn("text-right", wide)}>Below peak</th>
          <th className={wide}>Against its backtest</th>
        </tr>
      </thead>
      <tbody>
        {s.sleeves.map((v) => (
          <tr key={v.space_id} className={`${table.row} hover:bg-raised`} onClick={() => router.push(`/space?id=${v.space_id}`)}>
            <td className="max-w-0 truncate font-semibold" title={v.name}>
              <Link href={`/space?id=${v.space_id}`} onClick={(e) => e.stopPropagation()} className="cursor-default">
                {v.name}
              </Link>
            </td>
            <td className={cn(wide, "whitespace-nowrap text-soft")}>{v.market === "core" ? "Fixed rule" : authorName(v.author)}</td>
            <td className={cn(wide, "whitespace-nowrap text-soft")}>{sleeveMarket(v.market)}</td>
            <td className="whitespace-nowrap text-soft">{v.space.holdings.length ? v.space.holdings.map((h) => h.symbol).join(", ") : v.space.waiting_orders ? "Orders waiting" : "Cash"}</td>
            <td className="text-right font-semibold">{money(v.space.equity, 2)}</td>
            <td className={cn("text-right", toneOfPct(v.space.total_return))}>{pctChange(v.space.total_return, 2)}</td>
            <td className={cn(wide, "text-right text-soft whitespace-nowrap")}>
              {pct(Math.abs(v.space.drawdown))} of {pct(v.space.limits.max_drawdown, 0)}
            </td>
            <td className={cn(wide, "whitespace-nowrap text-soft")}>{v.market === "core" ? "" : !v.tracking || v.tracking.in_range === null ? "Too early" : v.tracking.in_range ? "In range" : "Outside its range"}</td>
          </tr>
        ))}
        {s.plan.map((p) => (
          <tr key={p.name} className={table.row}>
            <td className="max-w-0 truncate font-semibold">{p.name}</td>
            <td colSpan={7} className="text-muted">
              Starting with {pct(p.weight, 0)} of the money
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Strategies it has stopped using, and what each one made or lost. */
export function Retired({ s }: { s: AiSpace }) {
  return (
    <table className={table.root}>
      <thead className={table.head}>
        <tr>
          <th className="w-full">Strategy</th>
          <th>Reason</th>
          <th className="text-right">Result</th>
          <th className="text-right">Retired</th>
        </tr>
      </thead>
      <tbody>
        {s.retired.map((r, i) => (
          <tr key={i} className={table.row}>
            <td className="max-w-0 truncate font-semibold" title={r.name}>
              {r.name}
            </td>
            <td className="text-soft">{r.reason}</td>
            <td className={cn("text-right", tone(r.came_out - r.put_in))}>{moneyChange(r.came_out - r.put_in, 2)}</td>
            <td className="text-right whitespace-nowrap text-muted"><Ago at={r.closed_at} /></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
