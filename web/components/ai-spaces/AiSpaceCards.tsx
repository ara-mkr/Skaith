"use client";

import Link from "next/link";
import { Spark } from "@/components/charts";
import { LifeLine } from "@/components/LifeLine";
import { type AiSpaceRow } from "@/lib/api";
import { cn, money, pctChange, tone } from "@/lib/format";
import { statusOf } from "./labels";

function Card({ s }: { s: AiSpaceRow }) {
  const st = statusOf(s);
  return (
    <Link href={`/ai-space?id=${s.id}`} className={cn("block rounded-lg border border-line bg-panel p-5 transition-colors hover:border-line-strong", s.status === "dead" && "opacity-75")}>
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <p className="truncate font-semibold">{s.name}</p>
          <p className="truncate text-body text-muted">
            {s.venue === "broker_live" && <span className="font-medium text-warn">Real money. </span>}
            {s.team.length ? s.team.join(" + ") : "Built-in rules"}
          </p>
        </div>
        <span className={cn("shrink-0 text-body font-medium", st.cls)}>{st.text}</span>
      </div>
      <div className="mt-4 flex items-end justify-between gap-4">
        <p className="type-wide text-figure font-medium">
          {money(s.value)}
          <span className={cn("ml-2 text-section", tone(s.total_return))}>{pctChange(s.total_return)}</span>
        </p>
        <Spark values={s.spark} className="h-8 w-24" tint={s.total_return >= 0 ? "var(--up)" : "var(--down)"} />
      </div>
      <div className="mt-4">
        <LifeLine space={s} labels={false} />
      </div>
      <p className="mt-3 truncate text-body text-soft">
        {s.status === "dead" ? s.end_reason : s.stage || (s.strategies.length ? s.strategies.join(", ") : "Nothing it trusts yet")}
      </p>
    </Link>
  );
}

export function AiSpaceCards({ rows }: { rows: AiSpaceRow[] }) {
  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
      {rows.map((s) => (
        <Card key={s.id} s={s} />
      ))}
    </div>
  );
}
