"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo } from "react";
import { Flash, SortHead, showMenu, table, useSort, type Column } from "@/components/ui";
import type { Holding, SpaceDetail } from "@/lib/api";
import { cn, held, money, moneyChange, pct, pctChange, price, tone, toneOfPct } from "@/lib/format";

const wide = "hidden @3xl:table-cell";
const gain = (h: Holding) => (h.average_price ? h.price / h.average_price - 1 : 0);

const COLUMNS: Column<Holding>[] = [
  { id: "symbol", label: "Symbol", by: (h) => h.symbol },
  { id: "amount", label: "Amount", number: true, by: (h) => h.quantity },
  { id: "paid", label: "Paid", title: "Average price paid", number: true, by: (h) => h.average_price, className: wide },
  { id: "now", label: "Now", title: "Latest price", number: true, by: (h) => h.price, className: wide },
  { id: "value", label: "Value", number: true, by: (h) => h.value },
  { id: "share", label: "Share", title: "Share of the space", number: true, by: (h) => h.weight },
  { id: "gain", label: "Gain", number: true, by: (h) => h.pnl },
  { id: "percent", label: "Gain %", number: true, by: gain },
];

/** What the space owns, with the total pinned at the bottom. */
export function Holdings({ s, onTrades }: { s: SpaceDetail; onTrades: () => void }) {
  const router = useRouter();
  const sort = useSort("holdings", s.holdings, COLUMNS);
  const sum = useMemo(() => {
    const value = s.holdings.reduce((t, h) => t + h.value, 0);
    const pnl = s.holdings.reduce((t, h) => t + h.pnl, 0);
    return { value, pnl, share: s.equity ? value / s.equity : 0, percent: value - pnl ? pnl / (value - pnl) : 0 };
  }, [s.holdings, s.equity]);
  if (!s.holdings.length) return <p className="px-6 py-4 text-soft">All {money(s.cash)} is in cash.</p>;
  // Coins are held in small fractions, funds are not. One choice for the whole column.
  const digits = s.holdings.some((h) => h.symbol.includes("/")) ? 5 : 2;
  const amount = (n: number) => held(n.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits }));
  return (
    <table className={table.root}>
      <thead className={table.head}>
        <SortHead columns={COLUMNS} sort={sort} />
      </thead>
      <tbody>
        {sort.sorted.map((h) => (
          <tr
            key={h.symbol}
            className={`${table.row} hover:bg-raised`}
            onContextMenu={(e) =>
              showMenu(e, h.symbol, [
                { label: "Open chart", onSelect: () => router.push(`/chart?symbol=${encodeURIComponent(h.symbol)}`) },
                { label: "Copy symbol", onSelect: () => void navigator.clipboard.writeText(h.symbol) },
                { label: "Show trades", onSelect: onTrades },
              ])
            }
          >
            <td className="font-semibold">
              <Link href={`/chart?symbol=${encodeURIComponent(h.symbol)}`} className="hover:underline">
                {h.symbol}
              </Link>
            </td>
            <td className="text-right">{amount(h.quantity)}</td>
            <td className={cn(wide, "text-right")}>{price(h.average_price)}</td>
            <td className={cn(wide, "text-right")}>
              <Flash value={h.price}>{price(h.price)}</Flash>
            </td>
            <td className="text-right font-semibold">{money(h.value, 2)}</td>
            <td className="text-right text-soft">{pct(h.weight)}</td>
            <td className={cn("text-right", tone(Number(h.pnl.toFixed(2))))}>{moneyChange(h.pnl, 2)}</td>
            <td className={cn("text-right", toneOfPct(gain(h)))}>{pctChange(gain(h), 2)}</td>
          </tr>
        ))}
      </tbody>
      <tfoot className="[&_td]:sticky [&_td]:bottom-0 [&_td]:h-(--row) [&_td]:bg-panel [&_td]:px-3 [&_td]:shadow-[inset_0_1px_0_var(--line)] [&_td:first-child]:pl-6 [&_td:last-child]:pr-6">
        <tr>
          <td className="font-semibold">Total</td>
          <td />
          <td className={wide} />
          <td className={wide} />
          <td className="text-right font-semibold">{money(sum.value, 2)}</td>
          <td className="text-right text-soft">{pct(sum.share)}</td>
          <td className={cn("text-right", tone(Number(sum.pnl.toFixed(2))))}>{moneyChange(sum.pnl, 2)}</td>
          <td className={cn("text-right", toneOfPct(sum.percent))}>{pctChange(sum.percent, 2)}</td>
        </tr>
      </tfoot>
    </table>
  );
}
