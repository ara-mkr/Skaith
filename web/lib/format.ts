export function fmtCurrency(value: number, digits = 2): string {
  return value.toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function fmtSignedCurrency(value: number, digits = 2): string {
  const abs = fmtCurrency(Math.abs(value), digits);
  return value > 0 ? `+${abs}` : value < 0 ? `−${abs}` : abs;
}

export function fmtPrice(value: number): string {
  if (Math.abs(value) >= 1000) {
    return value.toLocaleString("en-US", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
  }
  if (Math.abs(value) >= 1) {
    return value.toFixed(2);
  }
  return value.toFixed(4);
}

export function fmtPct(ratio: number, digits = 2): string {
  const pct = ratio * 100;
  return `${pct >= 0 ? "" : "−"}${Math.abs(pct).toFixed(digits)}%`;
}

export function fmtSignedPct(pctValue: number, digits = 2): string {
  return `${pctValue > 0 ? "+" : pctValue < 0 ? "−" : ""}${Math.abs(pctValue).toFixed(digits)}%`;
}

export function fmtVolume(value: number): string {
  if (value >= 1_000_000_000) return `${(value / 1_000_000_000).toFixed(2)}B`;
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(2)}M`;
  if (value >= 1_000) return `${(value / 1_000).toFixed(1)}K`;
  return String(Math.round(value));
}

export function fmtTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toISOString().replace("T", " ").slice(0, 19);
}

export function fmtShortDate(iso: string): string {
  return iso.slice(0, 10);
}

export function toUnixSeconds(iso: string): number {
  const ms = Date.parse(iso);
  return Number.isNaN(ms) ? 0 : Math.floor(ms / 1000);
}

export function cn(...classes: Array<string | false | null | undefined>): string {
  return classes.filter(Boolean).join(" ");
}
