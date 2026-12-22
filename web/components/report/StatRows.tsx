"use client";

import { type Stats } from "@/lib/api";
import { pct, ratio } from "@/lib/format";

export function StatRows({ mine, other, names }: { mine: Stats; other: Stats; names: [string, string] }) {
  const rows: [string, string, string][] = [
    ["Return a year", pct(mine.cagr), pct(other.cagr)],
    ["Sharpe", ratio(mine.sharpe), ratio(other.sharpe)],
    ["Worst fall", pct(mine.max_drawdown), pct(other.max_drawdown)],
    ["Volatility", pct(mine.volatility), pct(other.volatility)],
    ["Worst day", pct(mine.worst_day), pct(other.worst_day)],
    ["Longest time under water", `${(mine.longest_drawdown_days / 365).toFixed(1)} years`, `${(other.longest_drawdown_days / 365).toFixed(1)} years`],
  ];
  return (
    <table className="type-narrow w-full text-[14px]">
      <thead className="text-muted">
        <tr>
          <th />
          <th className="pb-2 pl-4 text-right font-medium">{names[0]}</th>
          <th className="pb-2 pl-4 text-right font-medium">{names[1]}</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(([label, a, b]) => (
          <tr key={label} className="border-t border-line">
            <td className="py-1.5 text-soft">{label}</td>
            <td className="py-1.5 pl-4 text-right font-semibold">{a}</td>
            <td className="py-1.5 pl-4 text-right text-soft">{b}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
