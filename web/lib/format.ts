const MINUS = "\u2212";

function signed(text: string, value: number): string {
  return value < 0 ? `${MINUS}${text}` : text;
}

/** Set by `lib/look.ts` when balances are hidden, for a shared screen. */
let hidden = false;
export function hideMoney(on: boolean) {
  hidden = on;
}
const HIDDEN = "$••••";

/** The person's own money: $1,234.56, or dots while balances are hidden. */
export const money = (value: number, digits?: number) => (hidden ? HIDDEN : dollars(value, digits));

/** How much of something is held. With a price beside it this gives the money away, so it is hidden too. */
export const held = (text: string) => (hidden ? "••••" : text);

/** The same for words that came with amounts in them, such as a log line. */
export const veiled = (text: string) =>
  hidden ? text.replace(/[+\u2212-]?\$-?[\d,]+(\.\d+)?/g, HIDDEN).replace(/(\b(?:Bought|Sold) |: )[\d,.]+(?:e[+-]?\d+)?(?= )/g, "$1••••") : text;

/** $1,234.56, for amounts that say nothing about the person. Cents are dropped above $10,000 unless asked for. */
export function dollars(value: number, digits?: number): string {
  const d = digits ?? (Math.abs(value) >= 10_000 ? 0 : 2);
  const text = Math.abs(value).toLocaleString("en-US", {
    minimumFractionDigits: d,
    maximumFractionDigits: d,
  });
  return signed(`$${text}`, Number(value.toFixed(d)));
}

/** +$12.00 or −$12.00. The sign carries the meaning, so colour is never needed to read it. */
export function moneyChange(value: number, digits?: number): string {
  return hidden ? HIDDEN : dollarChange(value, digits);
}
export function dollarChange(value: number, digits?: number): string {
  return `${value > 0 ? "+" : ""}${dollars(value, digits)}`;
}

/** Fraction to percent: 0.0834 is 8.3%. */
export function pct(value: number, digits = 1): string {
  const n = Math.abs(value * 100).toLocaleString("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
  return signed(`${n}%`, Number((value * 100).toFixed(digits)));
}

export function pctChange(value: number, digits = 1): string {
  return `${Number((value * 100).toFixed(digits)) > 0 ? "+" : ""}${pct(value, digits)}`;
}

export function ratio(value: number, digits = 2): string {
  return signed(Math.abs(value).toFixed(digits), Number(value.toFixed(digits)));
}

export function price(value: number): string {
  const digits = Math.abs(value) >= 1 ? 2 : 5;
  return value.toLocaleString("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function quantity(value: number): string {
  return value.toLocaleString("en-US", { maximumFractionDigits: value >= 100 ? 2 : 5 });
}

export function compact(value: number): string {
  return value.toLocaleString("en-US", { notation: "compact", maximumFractionDigits: 1 });
}

/** Calendar dates from the server are UTC sessions; show them without shifting the day. */
export function day(iso: string): string {
  return new Date(iso).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

/** Moments in time are shown in the viewer's own time zone. Joined by hand: Safari's engine writes "at" between them. */
export function moment(iso: string): string {
  const at = new Date(iso);
  const date = at.toLocaleDateString("en-GB", { day: "numeric", month: "short" });
  return `${date}, ${at.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}`;
}

export function ago(iso: string): string {
  const seconds = Math.max(0, (Date.now() - Date.parse(iso)) / 1000);
  if (seconds < 60) return "just now";
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`;
  if (seconds < 86_400) return `${Math.floor(seconds / 3600)} h ago`;
  if (seconds < 7 * 86_400) return `${Math.floor(seconds / 86_400)} d ago`;
  return day(iso);
}

/** Green or red for a share of money, and neither when it would read as 0.00%. */
export const toneOfPct = (value: number) => tone(Number((value * 100).toFixed(2)));

export function tone(value: number): string {
  return value > 0 ? "text-up" : value < 0 ? "text-down" : "text-soft";
}

export function cn(...classes: Array<string | false | null | undefined>): string {
  return classes.filter(Boolean).join(" ");
}
