"use client";

import { useMemo, useState } from "react";
import { Views } from "@/components/ui";
import type { MoneyPoint } from "@/lib/api";
import { useLayout } from "@/lib/layout";

const DAY = 86_400_000;
const RANGES = [
  { id: "1D", label: "1D", days: 1 },
  { id: "1W", label: "1W", days: 7 },
  { id: "1M", label: "1M", days: 31 },
  { id: "all", label: "All", days: Infinity },
];

/**
 * A value over time with a choice of range, remembered under `name`. `then` is the moment being pointed at on the chart,
 * for a figure that follows it.
 */
export function useCurve(curve: MoneyPoint[] | undefined, name: string) {
  const [saved, setRange] = useLayout<string>(`${name}.range`, "all");
  const range = RANGES.find((r) => r.id === saved) ?? RANGES[3];
  const cursor = useState<number | null>(null);
  const points = useMemo(() => {
    const all = curve ?? [];
    const from = Date.now() - range.days * DAY;
    const some = all.filter((p) => Date.parse(p.at) >= from);
    // A range with nothing in it yet shows everything instead of an empty chart.
    return some.length > 2 ? some : all;
  }, [curve, range]);
  const at = cursor[0];
  return {
    points,
    cursor,
    then: at === null ? null : (points[at] ?? null),
    ranges: <Views label="Time shown" value={range.id} onChange={setRange} options={RANGES} />,
  };
}
