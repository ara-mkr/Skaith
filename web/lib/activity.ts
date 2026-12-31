import type { AuditEvent } from "@/lib/api";
import { held, money, pct, price as formatPrice, veiled } from "@/lib/format";

/** One line of the activity log in words. The raw record stays available beside it. */
export interface Entry {
  event: string;
  space: string;
  symbol: string;
  quantity: string;
  price: string;
  why: string;
  /** Refusals and stops stand out; everything else is plain. */
  mark: "" | "warn" | "down";
  /** When the risk check passed, for a fill it was folded into. */
  approvedAt?: string;
  raw: AuditEvent;
}

const text = (v: unknown) => (typeof v === "string" ? v : "");
const number = (v: unknown) => (typeof v === "number" ? v : undefined);
const fixed = (n: number, digits: number) => n.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
const sentence = (s: string) => s.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());

function describe(e: AuditEvent): Entry {
  const p = e.payload;
  const qty = number(p.quantity);
  const at = number(p.price);
  const entry: Entry = {
    event: sentence(e.action),
    space: text(p.name),
    symbol: text(p.symbol),
    quantity: qty === undefined ? "" : held(fixed(qty, text(p.symbol).includes("/") ? 5 : 2)),
    price: at === undefined ? "" : formatPrice(at),
    why: veiled(sentence(text(p.reason))),
    mark: "",
    raw: e,
  };
  const set = (event: string, why = entry.why, mark: Entry["mark"] = "") => ({ ...entry, event, why, mark });
  const amount = (label: string, v: unknown) => (number(v) === undefined ? "" : `${label} ${money(v as number)}`);

  switch (`${e.category}/${e.action}`) {
    case "order/fill":
      return set(p.side === "sell" ? "Sold" : "Bought");
    case "order/submit":
      return set("Sent to broker");
    case "order/reject":
      return set("Refused", entry.why, "warn");
    case "order/broker_error":
      return set("Broker failed", entry.why, "down");
    case "order/decision": {
      const orders = number(p.orders) ?? 0;
      const targets = Object.entries((p.targets ?? {}) as Record<string, number>).map(([s, w]) => `${s} ${pct(w, 0)}`);
      return set(orders ? `Planned ${orders} ${orders === 1 ? "order" : "orders"}` : "No trade", targets.length ? `Target ${targets.join(", ")}` : "Target all cash");
    }
    case "order/space_created":
    case "order/ai_space_created":
      return set("Started", amount("With", p.capital));
    case "order/space_removed":
      return set("Removed", amount("Ended at", p.final_equity));
    case "order/ai_space_removed":
      return set("Removed", amount("Ended at", p.value));
    case "order/ai_space_shut_down":
      return set("Closed at its floor", amount("Ended at", p.value), "down");
    case "order/space_halted":
      return set("Stopped at its limit", entry.why, "warn");
    case "order/ai_space_decision":
      return set("Chose strategies", Array.isArray(p.chosen) && p.chosen.length ? p.chosen.join(", ") : text(p.chosen) || `Kept none of ${number(p.ideas) ?? 0} ideas`);
    case "risk/approve":
      return set("Passed risk check", "");
    case "risk/reject":
      return set("Refused", entry.why, "warn");
    case "risk/broker_connected":
      return set("Connected broker", p.account === "live" ? "Real-money account" : "Paper account");
    case "risk/limits_changed":
      return set("Limits changed", "");
    case "kill_switch/trigger":
      return set("Stopped all trading", entry.why, "down");
    case "kill_switch/reset":
      return set("Allowed trading", "");
    case "reconciliation/matched":
      return set("Accounts match", "");
    case "reconciliation/mismatch":
      return set("Accounts differ", "", "down");
    case "promotion/evaluate":
      return set("Real money check", "");
  }
  if (e.category === "llm") {
    const tokens = (number(p.input_tokens) ?? 0) + (number(p.output_tokens) ?? 0) || (number(p.total_tokens) ?? 0);
    const cost = number(p.cost_usd);
    const facts = [text(p.model) || text(p.provider), tokens ? `${tokens.toLocaleString("en-US")} tokens` : "", cost ? money(cost, 3) : ""];
    return set("AI call", facts.filter(Boolean).join(", "));
  }
  return entry;
}

/**
 * Newest first. A fill absorbs the risk approval that let it through: same space, same symbol, within a
 * minute. Approvals that matched no fill are kept as their own rows, so nothing disappears.
 */
export function entries(events: AuditEvent[], risk: AuditEvent[]): Entry[] {
  const approvals = risk.filter((e) => e.action === "approve");
  const folded = new Set<string>();
  const key = (e: AuditEvent) => `${e.timestamp} ${text(e.payload.client_order_id)}`;
  const rows = events.map((e) => {
    const entry = describe(e);
    if (e.category !== "order" || e.action !== "fill") return entry;
    const match = approvals.find(
      (a) =>
        !folded.has(key(a)) &&
        a.payload.symbol === e.payload.symbol &&
        text(a.payload.client_order_id).startsWith(`${text(e.payload.space)}-`) &&
        Math.abs(Date.parse(a.timestamp) - Date.parse(e.timestamp)) < 60_000,
    );
    if (!match) return entry;
    folded.add(key(match));
    return { ...entry, approvedAt: match.timestamp };
  });
  return rows.filter((r) => !(r.raw.category === "risk" && r.raw.action === "approve" && folded.has(key(r.raw))));
}
