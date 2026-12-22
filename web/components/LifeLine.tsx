import type { AiSpaceRow } from "@/lib/api";
import { cn, money } from "@/lib/format";

/**
 * Where the money stands between being shut down and doubling. The scale is logarithmic, so
 * halving and doubling are equally far from the start.
 */
export function LifeLine({ space, labels = true }: { space: Pick<AiSpaceRow, "value" | "capital" | "floor_value" | "status">; labels?: boolean }) {
  const { value, capital, floor_value: floor } = space;
  const top = Math.max(capital * 2, value * 1.15);
  const at = (v: number) => Math.min(1, Math.max(0, Math.log(Math.max(v, floor) / floor) / Math.log(top / floor)));
  const now = at(value);
  const start = at(capital);
  const pos = (n: number) => `${(n * 100).toFixed(2)}%`;
  const dead = space.status === "dead";
  return (
    <div role="img" aria-label={`Worth ${money(value)}. Shut down at ${money(floor)}, started with ${money(capital)}.`}>
      <div className="relative h-4">
        <div className="absolute inset-x-0 top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-line" />
        <div
          className={cn("absolute top-1/2 h-1.5 -translate-y-1/2 rounded-full", value >= capital ? "bg-up" : "bg-down")}
          style={{ left: pos(Math.min(now, start)), width: pos(Math.abs(now - start)) }}
        />
        <div className="absolute top-0 left-0 h-4 w-[3px] rounded-full bg-down" />
        <div className="absolute top-0.5 h-3 w-0.5 -translate-x-1/2 bg-soft" style={{ left: pos(start) }} />
        <div className={cn("absolute top-1/2 size-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-ground", dead ? "bg-down" : "bg-ink")} style={{ left: pos(now) }} />
      </div>
      {labels && (
        <div aria-hidden className="relative mt-1 h-5 text-[12.5px] text-muted">
          <span className="absolute left-0">Shut down {money(floor)}</span>
          <span className="absolute -translate-x-1/2 whitespace-nowrap" style={{ left: pos(start) }}>
            Start {money(capital)}
          </span>
          {top === capital * 2 && <span className="absolute right-0 hidden sm:inline">{money(top)}</span>}
        </div>
      )}
    </div>
  );
}
