"use client";

import Link from "next/link";
import type { Fill, Overview } from "@/lib/api";
import { Ago } from "@/components/ui";
import { held, price, veiled } from "@/lib/format";

/** Trades made by one space on one day belong together. */
function groups(fills: Fill[]) {
  const out: { key: string; space: string; id: string; at: string; fills: Fill[] }[] = [];
  for (const f of fills) {
    const key = `${f.space_id} ${f.filled_at.slice(0, 10)}`;
    const last = out.find((g) => g.key === key);
    if (last) last.fills.push(f);
    else out.push({ key, space: f.space ?? "", id: f.space_id ?? "", at: f.filled_at, fills: [f] });
  }
  return out;
}

export function Recent({ data }: { data: Overview }) {
  const attention = data.recent_events.filter((e) => e.kind === "halt" || e.kind === "warning").slice(0, 3);
  const trades = groups(data.recent_fills);
  if (!attention.length && !trades.length) return <p className="text-muted">No trades yet.</p>;
  return (
    <ul className="space-y-3">
      {attention.map((e, i) => (
        <li key={i} className={e.kind === "halt" ? "text-down" : "text-warn"}>
          <Head space={e.space ?? ""} id={e.space_id ?? ""} at={e.at} />
          {veiled(e.text)}
        </li>
      ))}
      {trades.map((g) => (
        <li key={g.key}>
          <Head space={g.space} id={g.id} at={g.at} />
          <ul className="type-narrow">
            {g.fills.map((f) => (
              <li key={f.id} className="flex justify-between gap-3">
                <span>
                  {f.side === "buy" ? "Bought" : "Sold"} <span className="font-semibold">{f.symbol}</span>
                </span>
                <span className="text-soft">
                  {held(f.quantity.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }))} at {price(f.price)}
                </span>
              </li>
            ))}
          </ul>
        </li>
      ))}
    </ul>
  );
}

const Head = ({ space, id, at }: { space: string; id: string; at: string }) => (
  <span className="flex justify-between gap-3 text-meta text-muted">
    <Link href={`/space?id=${id}`} className="truncate font-medium hover:text-ink hover:underline">
      {space}
    </Link>
    <Ago at={at} className="shrink-0" />
  </span>
);
