"use client";

import { type AiSpaceRow, type Cycle, type Market, type StyleId } from "@/lib/api";

export const MARKET_NAMES: Record<Market, string> = {
  crypto: "Crypto",
  cross_asset: "Stocks, bonds, gold and more",
  sectors: "US sectors",
  us_index: "US index funds",
};

/** Where a running part of a space belongs. The core holding is not in a market: it is the money left over. */
export const sleeveMarket = (market: Market | "core") => (market === "core" ? "Unused money" : MARKET_NAMES[market]);

export const STYLES: { id: StyleId; label: string; note: string }[] = [
  { id: "careful", label: "Careful", note: "Small swings. Drops a strategy after a 15% fall." },
  { id: "balanced", label: "Balanced", note: "Medium swings. Drops a strategy after a 25% fall." },
  { id: "bold", label: "Bold", note: "Always fully invested. Drops a strategy after a 40% fall." },
];

/** Who writes and picks its strategies. Without a model, fixed rules do. */
export const teamName = (team: string[]) => team.map((t) => (t === "builtin" ? "Built-in rules" : t)).join(" + ") || "Built-in rules";

export function statusOf(s: AiSpaceRow): { text: string; cls: string } {
  if (s.status === "dead") return { text: "Closed at its floor", cls: "dot text-down [--dot:var(--down)]" };
  if (s.status === "cashed_out") return { text: "Closed", cls: "dot text-muted" };
  if (s.status === "paused") return { text: "Paused", cls: "dot text-muted" };
  if (s.stage) return { text: "Researching", cls: "dot text-ink [--dot:var(--ink)]" };
  if (s.invested > 0) return { text: "Trading", cls: "dot text-soft [--dot:var(--brand)]" };
  if (s.strategies.length) return { text: "Waiting for a signal", cls: "dot text-soft" };
  return { text: "In cash", cls: "dot text-soft" };
}

/** What set a research round off. */
export const TRIGGERS: Record<Cycle["trigger"], string> = {
  start: "First round",
  schedule: "Weekly round",
  stop: "After a strategy was stopped",
  asked: "Asked by you",
};
export const isModel = (author: string) => author !== "generator" && author !== "textbook";
export const authorName = (a: string) => (a === "generator" ? "Generated" : a === "textbook" ? "Textbook" : a);
