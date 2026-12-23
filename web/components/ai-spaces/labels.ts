"use client";

import { type AiSpaceRow, type Market, type StyleId } from "@/lib/api";

export const MARKET_NAMES: Record<Market, string> = {
  crypto: "Crypto",
  cross_asset: "Stocks, bonds, gold and more",
  sectors: "US sectors",
  us_index: "US index funds",
};

export const STYLES: { id: StyleId; label: string; note: string }[] = [
  { id: "careful", label: "Careful", note: "Small swings. Drops a strategy after a 15% fall." },
  { id: "balanced", label: "Balanced", note: "Medium swings. Drops a strategy after a 25% fall." },
  { id: "bold", label: "Bold", note: "Always all in. Drops a strategy after a 40% fall." },
];

export function statusOf(s: AiSpaceRow): { text: string; cls: string } {
  if (s.status === "dead") return { text: "Shut down", cls: "dot text-down [--dot:var(--down)]" };
  if (s.status === "cashed_out") return { text: "Cashed out", cls: "dot text-muted" };
  if (s.status === "paused") return { text: "Paused", cls: "dot text-muted" };
  if (s.stage) return { text: "Thinking", cls: "dot text-ink [--dot:var(--ink)]" };
  if (s.invested > 0) return { text: "Trading", cls: "dot text-soft [--dot:var(--brand)]" };
  if (s.strategies.length) return { text: "Waiting for its moment", cls: "dot text-soft" };
  return { text: "Waiting in cash", cls: "dot text-soft" };
}
