import type { UTCTimestamp } from "lightweight-charts";
import type { BarItem, Timeframe } from "@/lib/api";

export interface LinePoint {
  time: UTCTimestamp;
  value: number;
}

export function calcSma(bars: BarItem[], period: number): LinePoint[] {
  const out: LinePoint[] = [];
  let sum = 0;
  for (let i = 0; i < bars.length; i += 1) {
    sum += bars[i].close;
    if (i >= period) sum -= bars[i - period].close;
    if (i >= period - 1) out.push({ time: bars[i].time as UTCTimestamp, value: sum / period });
  }
  return out;
}

export function calcEma(bars: BarItem[], period: number): LinePoint[] {
  if (bars.length < period) return [];
  const k = 2 / (period + 1);
  let ema = 0;
  for (let i = 0; i < period; i += 1) ema += bars[i].close;
  ema /= period;
  const out: LinePoint[] = [{ time: bars[period - 1].time as UTCTimestamp, value: ema }];
  for (let i = period; i < bars.length; i += 1) {
    ema = bars[i].close * k + ema * (1 - k);
    out.push({ time: bars[i].time as UTCTimestamp, value: ema });
  }
  return out;
}

function emaFromValues(values: number[], period: number): number[] {
  if (values.length === 0) return [];
  const k = 2 / (period + 1);
  const out: number[] = [];
  let ema = values[0];
  out.push(ema);
  for (let i = 1; i < values.length; i += 1) {
    ema = values[i] * k + ema * (1 - k);
    out.push(ema);
  }
  return out;
}

export function calcBollinger(bars: BarItem[], period = 20, mult = 2) {
  const upper: LinePoint[] = [];
  const lower: LinePoint[] = [];
  for (let i = period - 1; i < bars.length; i += 1) {
    let sum = 0;
    for (let j = i - period + 1; j <= i; j += 1) sum += bars[j].close;
    const mean = sum / period;
    let sq = 0;
    for (let j = i - period + 1; j <= i; j += 1) {
      const d = bars[j].close - mean;
      sq += d * d;
    }
    const sd = Math.sqrt(sq / period);
    const t = bars[i].time as UTCTimestamp;
    upper.push({ time: t, value: mean + mult * sd });
    lower.push({ time: t, value: mean - mult * sd });
  }
  return { upper, lower };
}

export function calcRollingVwap(bars: BarItem[], window = 20): LinePoint[] {
  const out: LinePoint[] = [];
  let pvSum = 0;
  let vSum = 0;
  for (let i = 0; i < bars.length; i += 1) {
    const tp = (bars[i].high + bars[i].low + bars[i].close) / 3;
    pvSum += tp * bars[i].volume;
    vSum += bars[i].volume;
    if (i >= window) {
      const oldTp =
        (bars[i - window].high + bars[i - window].low + bars[i - window].close) / 3;
      pvSum -= oldTp * bars[i - window].volume;
      vSum -= bars[i - window].volume;
    }
    if (vSum > 0) {
      out.push({ time: bars[i].time as UTCTimestamp, value: pvSum / vSum });
    }
  }
  return out;
}

export function calcRsi(bars: BarItem[], period = 14): LinePoint[] {
  if (bars.length <= period) return [];
  let gains = 0;
  let losses = 0;
  for (let i = 1; i <= period; i += 1) {
    const diff = bars[i].close - bars[i - 1].close;
    if (diff > 0) gains += diff;
    else losses -= diff;
  }
  let avgGain = gains / period;
  let avgLoss = losses / period;
  const out: LinePoint[] = [];
  for (let i = period; i < bars.length; i += 1) {
    if (i > period) {
      const diff = bars[i].close - bars[i - 1].close;
      avgGain = (avgGain * (period - 1) + Math.max(diff, 0)) / period;
      avgLoss = (avgLoss * (period - 1) + Math.max(-diff, 0)) / period;
    }
    const rsi =
      avgLoss <= 1e-12 ? (avgGain > 0 ? 100 : 50) : 100 - 100 / (1 + avgGain / avgLoss);
    out.push({ time: bars[i].time as UTCTimestamp, value: rsi });
  }
  return out;
}

export function calcMacd(bars: BarItem[], fast = 12, slow = 26, signal = 9) {
  if (bars.length < slow + signal) {
    return { macd: [] as LinePoint[], signal: [] as LinePoint[], hist: [] as Array<LinePoint & { color: string }> };
  }
  const closes = bars.map((b) => b.close);
  const emaFast = emaFromValues(closes, fast);
  const emaSlow = emaFromValues(closes, slow);
  const macdVals = emaFast.map((v, i) => v - emaSlow[i]);
  const sigVals = emaFromValues(macdVals.slice(slow - 1), signal);
  const macd: LinePoint[] = [];
  const sig: LinePoint[] = [];
  const hist: Array<LinePoint & { color: string }> = [];
  for (let i = 0; i < sigVals.length; i += 1) {
    const barIdx = slow - 1 + i;
    const t = bars[barIdx].time as UTCTimestamp;
    const m = macdVals[barIdx];
    const s = sigVals[i];
    const h = m - s;
    macd.push({ time: t, value: m });
    sig.push({ time: t, value: s });
    hist.push({
      time: t,
      value: h,
      color: h >= 0 ? "rgba(18, 179, 116, 0.55)" : "rgba(242, 85, 95, 0.55)",
    });
  }
  return { macd, signal: sig, hist };
}

export function calcAtr(bars: BarItem[], period = 14): { atr: number; atrPct: number } | null {
  if (bars.length <= period) return null;
  let sum = 0;
  for (let i = bars.length - period; i < bars.length; i += 1) {
    const prevClose = bars[i - 1].close;
    const tr = Math.max(
      bars[i].high - bars[i].low,
      Math.abs(bars[i].high - prevClose),
      Math.abs(bars[i].low - prevClose)
    );
    sum += tr;
  }
  const atr = sum / period;
  const lastClose = bars[bars.length - 1].close;
  return { atr, atrPct: lastClose > 0 ? (atr / lastClose) * 100 : 0 };
}

export function calcNormalizedCompare(baseBars: BarItem[], compareBars: BarItem[]): LinePoint[] {
  if (baseBars.length === 0 || compareBars.length === 0) return [];
  const compareByTime = new Map(compareBars.map((b) => [b.time, b.close]));
  const out: LinePoint[] = [];
  let anchor: number | null = null;
  for (const b of baseBars) {
    const c = compareByTime.get(b.time);
    if (c === undefined || c <= 0) continue;
    if (anchor === null) anchor = c;
    out.push({
      time: b.time as UTCTimestamp,
      value: ((c - anchor) / anchor) * 100,
    });
  }
  return out;
}

export function barsToCsv(symbol: string, timeframe: Timeframe, bars: BarItem[]): string {
  const header = "timestamp_utc,symbol,timeframe,open,high,low,close,volume";
  const rows = bars.map(
    (b) =>
      `${new Date(b.time * 1000).toISOString()},${symbol},${timeframe},${b.open},${b.high},${b.low},${b.close},${b.volume}`
  );
  return [header, ...rows].join("\n");
}
