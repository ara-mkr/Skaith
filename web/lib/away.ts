import type { Overview } from "./api.ts";

/** The clock has to jump by this much between two looks before it counts as time away. */
export const AWAY = 10 * 60_000;

/** What happened between two moments, as short phrases. Empty when nothing did. */
export function whileAway(since: number, before: Pick<Overview, "equity" | "unread">, now: Pick<Overview, "equity" | "unread" | "recent_fills" | "halted">, change: (n: number) => string): string[] {
  const trades = now.recent_fills.filter((f) => Date.parse(f.filled_at) > since).length;
  // The engine sends only the latest few, so a full list may not be all of them.
  const many = trades > 0 && trades === now.recent_fills.length;
  const moved = Number((now.equity - before.equity).toFixed(2));
  const notices = Math.max(0, now.unread - before.unread);
  return [
    now.halted && "All trading is stopped",
    trades > 0 && `${trades}${many ? " or more" : ""} ${trades === 1 && !many ? "trade" : "trades"}`,
    moved !== 0 && `your spaces moved by ${change(moved)}`,
    notices > 0 && `${notices} new ${notices === 1 ? "notice" : "notices"}`,
  ].filter((s): s is string => !!s);
}
