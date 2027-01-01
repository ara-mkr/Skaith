"use client";

import { type Stats } from "@/lib/api";
import { pct, ratio } from "@/lib/format";

const signed = (text: string, value: number) => (value > 0 ? `+${text}` : text);

/** The figures side by side, and how far apart they are. */
export function StatRows({ mine, other, benchmark }: { mine: Stats; other: Stats; benchmark: string }) {
  const share = (label: string, key: "cagr" | "max_drawdown" | "volatility" | "worst_day"): [string, string, string, string] => {
    // Taken from the rounded figures, so that the row adds up as printed.
    const gap = Number((mine[key] * 100).toFixed(1)) - Number((other[key] * 100).toFixed(1));
    return [label, pct(mine[key]), pct(other[key]), signed(ratio(gap, 1), Number(gap.toFixed(1)))];
  };
  const years = (days: number) => Number((days / 365).toFixed(1));
  const sharpe = Number(mine.sharpe.toFixed(2)) - Number(other.sharpe.toFixed(2));
  const under = years(mine.longest_drawdown_days) - years(other.longest_drawdown_days);
  const rows = [
    share("Return a year", "cagr"),
    ["Sharpe", ratio(mine.sharpe), ratio(other.sharpe), signed(ratio(sharpe), Number(sharpe.toFixed(2)))],
    share("Worst fall", "max_drawdown"),
    share("Volatility", "volatility"),
    share("Worst day", "worst_day"),
    ["Years below peak", years(mine.longest_drawdown_days).toFixed(1), years(other.longest_drawdown_days).toFixed(1), signed(ratio(under, 1), Number(under.toFixed(1)))],
  ];
  return (
    <table className="w-full text-body leading-[18px]">
      <thead className="text-meta text-muted">
        <tr>
          <th className="pb-1 text-left font-medium">
            <span className="sr-only">Figure</span>
          </th>
          <th className="pb-1 text-right font-medium">Strategy</th>
          <th className="max-w-20 truncate pb-1 pl-2 text-right font-medium" title={benchmark}>{benchmark}</th>
          <th className="pb-1 pl-2 text-right font-medium" title="Strategy minus benchmark. Percentages differ by points.">
            Gap
          </th>
        </tr>
      </thead>
      <tbody>
        {rows.map(([label, a, b, gap]) => (
          <tr key={label} className="border-t border-line">
            <td className="py-1.5 text-soft">{label}</td>
            <td className="py-1.5 pl-2 text-right font-medium">{a}</td>
            <td className="py-1.5 pl-2 text-right text-soft">{b}</td>
            <td className="py-1.5 pl-2 text-right">{gap}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
