"use client";

import type { Overview } from "@/lib/api";

const short = (name: string) => (name.length > 40 ? `${name.slice(0, 38).trimEnd()}…` : name);

/** Three questions to start from: about the person's own reports and spaces when there are any. */
export function starters(data: Overview | null): string[] {
  const failed = data?.recent_runs.find((r) => r.grade === "fail" || r.grade === "weak");
  const space = data?.space_rows[0];
  return [
    failed && `Why did ${short(failed.name)} fail its checks?`,
    space && `Is ${short(space.name)} behaving as its backtest said it would?`,
    "Test buying QQQ on dips while it is above its 200-day average",
    "Find an ETF strategy that never fell more than 20%",
    "Compare stocks, bonds and gold right now",
  ]
    .filter((s): s is string => !!s)
    .slice(0, 3);
}
