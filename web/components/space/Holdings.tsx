"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo } from "react";
import { DataTable, Flash, showMenu, type DataColumn } from "@/components/ui";
import type { Holding, SpaceDetail } from "@/lib/api";
import { held, money, moneyChange, pct, pctChange, price, tone, toneOfPct } from "@/lib/format";

const wide = "hidden @3xl:table-cell";
const gain = (h: Holding) => (h.average_price ? h.price / h.average_price - 1 : 0);

/** What the space owns, with the total pinned at the bottom. */
export function Holdings({ s, onTrades }: { s: SpaceDetail; onTrades: () => void }) {
  const router = useRouter();
  const sum = useMemo(() => {
    const value = s.holdings.reduce((t, h) => t + h.value, 0);
    const pnl = s.holdings.reduce((t, h) => t + h.pnl, 0);
    return { value, pnl, share: s.equity ? value / s.equity : 0, percent: value - pnl ? pnl / (value - pnl) : 0 };
  }, [s.holdings, s.equity]);
  if (!s.holdings.length) return <p className="px-6 py-4 text-soft">All {money(s.cash)} is in cash.</p>;
  // Coins are held in small fractions, funds are not. One choice for the whole column.
  const digits = s.holdings.some((h) => h.symbol.includes("/")) ? 5 : 2;
  const amount = (n: number) => held(n.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits }));
  const chart = (h: Holding) => `/chart?symbol=${encodeURIComponent(h.symbol)}`;
  const profit = (n: number) => <span className={tone(Number(n.toFixed(2)))}>{moneyChange(n, 2)}</span>;
  const percent = (n: number) => <span className={toneOfPct(n)}>{pctChange(n, 2)}</span>;
  const columns: DataColumn<Holding>[] = [
    {
      id: "symbol",
      label: "Symbol",
      by: (h) => h.symbol,
      look: "font-semibold",
      total: <span className="font-semibold">Total</span>,
      cell: (h) => (
        <Link href={chart(h)} className="hover:underline">
          {h.symbol}
        </Link>
      ),
    },
    { id: "amount", label: "Amount", number: true, by: (h) => h.quantity, cell: (h) => amount(h.quantity) },
    { id: "paid", label: "Paid", title: "Average price paid", number: true, by: (h) => h.average_price, className: wide, cell: (h) => price(h.average_price) },
    { id: "now", label: "Now", title: "Latest price", number: true, by: (h) => h.price, className: wide, cell: (h) => <Flash value={h.price}>{price(h.price)}</Flash> },
    { id: "value", label: "Value", number: true, by: (h) => h.value, look: "font-semibold", cell: (h) => money(h.value, 2), total: <span className="font-semibold">{money(sum.value, 2)}</span> },
    { id: "share", label: "Share", title: "Share of the space", number: true, by: (h) => h.weight, look: "text-soft", cell: (h) => pct(h.weight), total: <span className="text-soft">{pct(sum.share)}</span> },
    { id: "gain", label: "Gain", number: true, by: (h) => h.pnl, cell: (h) => profit(h.pnl), total: profit(sum.pnl) },
    { id: "percent", label: "Gain %", number: true, by: gain, cell: (h) => percent(gain(h)), total: percent(sum.percent) },
  ];
  return (
    <DataTable
      name="holdings"
      rows={s.holdings}
      columns={columns}
      rowKey={(h) => h.symbol}
      title={(h) => h.symbol}
      onOpen={(h) => router.push(chart(h))}
      wholeRow={false}
      onMenu={(e, h) =>
        showMenu(e, h.symbol, [
          { label: "Open chart", onSelect: () => router.push(chart(h)) },
          { label: "Copy symbol", onSelect: () => void navigator.clipboard.writeText(h.symbol) },
          { label: "Show trades", onSelect: onTrades },
        ])
      }
    />
  );
}
