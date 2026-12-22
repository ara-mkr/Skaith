"use client";

import { cn, pct } from "@/lib/format";

export function LimitBar({ label, used, limit }: { label: string; used: number; limit: number }) {
  const share = Math.min(1, Math.max(0, used) / limit);
  return (
    <div>
      <div className="flex justify-between text-[13.5px]">
        <span className="text-soft">{label}</span>
        <span>
          {pct(Math.max(0, used))} <span className="text-muted">of {pct(limit, 0)}</span>
        </span>
      </div>
      <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-line" role="meter" aria-label={label} aria-valuenow={Math.round(share * 100)} aria-valuemin={0} aria-valuemax={100}>
        <div className={cn("h-full", share > 0.8 ? "bg-down" : share > 0.5 ? "bg-warn" : "bg-soft")} style={{ width: `${share * 100}%` }} />
      </div>
    </div>
  );
}
