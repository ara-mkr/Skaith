"use client";

import { useId, useMemo, useState, type ReactNode } from "react";
import { useSize } from "@/lib/hooks";
import { cn, pct } from "@/lib/format";

export interface Series {
  key: string;
  label: string;
  color: string;
  values: number[];
  fill?: boolean;
}

interface TimeChartProps {
  title: string;
  times: string[];
  series: Series[];
  format: (v: number) => string;
  timeLabel: (iso: string) => string;
  /** Pixels, or "fill" to take the height left in a flex column. */
  height?: number | "fill";
  log?: boolean;
  zero?: boolean;
  /** Share of the width, at the right edge, that is covered by the seal. */
  sealed?: { share: number; content: ReactNode };
  marks?: { at: string; label: string }[];
  /** Shares the crosshair with another chart on the same dates. */
  cursor?: [number | null, (at: number | null) => void];
  /** Leaves out the dates, for a chart with another right below it on the same axis. */
  noDates?: boolean;
  /** A legend of names alone, for a screen that shows the values itself. */
  names?: boolean;
}

const PAD = { top: 14, right: 12, bottom: 26, left: 62 };
/** The line chart keeps its scale on the right, next to the newest value, as price charts do. */
const SCALE = 64;

const MINUTE = 60_000;
const DAY = 86_400_000;
const STEPS = [15 * MINUTE, 30 * MINUTE, 60 * MINUTE, 180 * MINUTE, 360 * MINUTE, 720 * MINUTE, DAY, 2 * DAY, 7 * DAY, 14 * DAY];
const MONTH_STEPS = [1, 2, 3, 6, 12, 24, 60, 120];

/** Round moments in the viewer's own time, at most `count` of them, each with a short label. */
function timeTicks(from: number, to: number, count: number): { at: number; label: string }[] {
  if (!(to > from) || count < 1) return [];
  const say = (at: number, o: Intl.DateTimeFormatOptions) => new Date(at).toLocaleString("en-GB", o);
  const out: { at: number; label: string }[] = [];
  const step = STEPS.find((s) => (to - from) / s <= count);
  if (step) {
    // Whole days from local midnight, so a tick is the start of a day and not some hour of it.
    const first = new Date(from);
    first.setHours(0, 0, 0, 0);
    for (let i = 0; ; i++) {
      const d = new Date(first);
      if (step >= DAY) d.setDate(d.getDate() + (i * step) / DAY);
      else d.setTime(first.getTime() + i * step);
      const at = d.getTime();
      if (at > to) break;
      if (at < from) continue;
      const midnight = d.getHours() === 0 && d.getMinutes() === 0;
      out.push({ at, label: midnight ? say(at, { day: "numeric", month: "short" }) : say(at, { hour: "2-digit", minute: "2-digit" }) });
    }
    return out;
  }
  const months = MONTH_STEPS.find((m) => (to - from) / (m * 30.4 * DAY) <= count) ?? 240;
  const d = new Date(from);
  const index = Math.ceil((d.getFullYear() * 12 + d.getMonth()) / months) * months;
  for (let m = index; ; m += months) {
    const at = new Date(Math.floor(m / 12), m % 12, 1).getTime();
    if (at > to) break;
    if (at >= from) out.push({ at, label: m % 12 === 0 || months >= 12 ? String(Math.floor(m / 12)) : say(at, { month: "short" }) });
  }
  return out;
}

function niceTicks(lo: number, hi: number, count: number): number[] {
  if (!(hi > lo)) return [lo];
  const raw = (hi - lo) / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => (hi - lo) / s <= count) ?? raw;
  const out: number[] = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-6; v += step) out.push(Math.abs(v) < step * 1e-6 ? 0 : v);
  return out;
}

function logTicks(lo: number, hi: number): number[] {
  const out: number[] = [];
  for (let e = Math.floor(Math.log10(lo)); e <= Math.ceil(Math.log10(hi)); e++)
    for (const m of [1, 2, 5]) {
      const v = m * 10 ** e;
      if (v >= lo * 0.999 && v <= hi * 1.001) out.push(v);
    }
  return out.length >= 2 ? out : niceTicks(lo, hi, 4);
}

/** Line chart with a crosshair readout, keyboard access, and an optional sealed region. */
export function TimeChart({
  title,
  times,
  series,
  format,
  timeLabel,
  height: tall = 300,
  log = false,
  zero = false,
  sealed,
  marks = [],
  cursor,
  noDates = false,
  names = false,
}: TimeChartProps) {
  const [ref, width, measured] = useSize<HTMLDivElement>();
  const height = tall === "fill" ? measured : tall;
  const own = useState<number | null>(null);
  const [hover, setHover] = cursor ?? own;
  const bottom = noDates ? 6 : PAD.bottom;
  const clip = useId();
  const n = times.length;
  const plotW = Math.max(0, width - SCALE);
  const dataW = plotW * (1 - (sealed?.share ?? 0));
  const plotH = Math.max(0, height - PAD.top - bottom);

  const { lo, hi, ticks } = useMemo(() => {
    let a = Infinity;
    let b = -Infinity;
    for (const s of series)
      for (const v of s.values) {
        if (v < a) a = v;
        if (v > b) b = v;
      }
    if (zero) {
      a = Math.min(a, 0);
      b = Math.max(b, 0);
    }
    if (!Number.isFinite(a)) return { lo: 0, hi: 1, ticks: [0, 1] };
    if (a === b) {
      a -= Math.abs(a) * 0.01 || 1;
      b += Math.abs(b) * 0.01 || 1;
    }
    // The same small gap above and below as on a plain scale, as a ratio.
    if (log && a > 0) {
      const room = (b / a) ** 0.04;
      return { lo: a / room, hi: b * room, ticks: logTicks(a / room, b * room) };
    }
    const gap = (b - a) * 0.05;
    const low = zero && a === 0 ? 0 : a - gap;
    const high = zero && b === 0 ? 0 : b + gap;
    return { lo: low, hi: high, ticks: niceTicks(low, high, 5) };
  }, [series, log, zero]);

  const useLog = log && lo > 0;
  const y = (v: number) => {
    const t = useLog ? Math.log(v / lo) / Math.log(hi / lo) : (v - lo) / (hi - lo);
    return PAD.top + plotH * (1 - t);
  };
  const stamps = useMemo(() => times.map((t) => Date.parse(t)), [times]);
  const from = stamps[0] ?? 0;
  const span = (stamps[n - 1] ?? 0) - from;
  // Placed by time, so a day the app was closed takes up a day and not one step.
  const x = (i: number) => (span > 0 ? ((stamps[i] - from) / span) * dataW : dataW / 2);
  const path = (values: number[]) =>
    values.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
  // Stretches with no readings, such as days the app was closed. The line there is a guess, so it is drawn as one.
  const gaps = useMemo(() => {
    const steps = stamps.slice(1).map((s, i) => s - stamps[i]);
    const usual = [...steps].sort((a, b) => a - b)[steps.length >> 1] ?? 0;
    return steps.map((s) => s > Math.max(26 * 60 * MINUTE, usual * 8));
  }, [stamps]);
  const gappy = gaps.some(Boolean);
  const solid = (values: number[]) =>
    gappy ? values.map((v, i) => `${i && !gaps[i - 1] ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("") : path(values);
  const guessed = (values: number[]) =>
    gaps.map((g, i) => (g ? `M${x(i).toFixed(1)},${y(values[i]).toFixed(1)}L${x(i + 1).toFixed(1)},${y(values[i + 1]).toFixed(1)}` : "")).join("");

  // The newest value of each line, as a tag on the scale. Tags that would overlap are moved a line apart.
  const tags = n && !sealed ? series.map((s) => ({ s, v: s.values[n - 1], y: y(s.values[n - 1]) })).sort((a, b) => a.y - b.y) : [];
  tags.forEach((e, i) => i > 0 && e.y - tags[i - 1].y < 18 && (e.y = tags[i - 1].y + 18));
  const dates = noDates ? [] : timeTicks(from, from + span, Math.max(2, Math.floor(dataW / 90)));

  const at = hover ?? n - 1;

  function move(clientX: number, rect: DOMRect) {
    const px = clientX - rect.left;
    if (px < 0 || px > dataW + 8) return setHover(null);
    // The nearest reading to the pointer.
    const want = from + (px / Math.max(dataW, 1)) * span;
    let lo = 0;
    let hi = n - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (stamps[mid] < want) lo = mid;
      else hi = mid;
    }
    setHover(want - stamps[lo] < stamps[hi] - want ? lo : hi);
  }

  return (
    <figure className={tall === "fill" ? "flex min-h-0 flex-1 flex-col" : undefined}>
      <figcaption className="mb-1 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 text-body">
        <span className="flex flex-wrap gap-x-5">
          {series.map((s) => (
            <span key={s.key} className="inline-flex items-baseline gap-2 text-soft">
              <span aria-hidden className="h-[3px] w-4 self-center rounded-full" style={{ background: s.color }} />
              {s.label}
              {!names && <span className="min-w-14 font-medium text-ink">{n ? format(s.values[at]) : ""}</span>}
            </span>
          ))}
        </span>
        {!names && <span className="text-muted">{n ? timeLabel(times[at]) : ""}</span>}
      </figcaption>
      <div ref={ref} className={cn("relative", tall === "fill" && "min-h-0 flex-1 overflow-hidden")} style={tall === "fill" ? undefined : { height }}>
        {width > 0 && height > 0 && n > 0 && (
          <svg
            width={width}
            height={height}
            role="img"
            aria-label={`${title}. Use the left and right arrow keys to read values.`}
            tabIndex={0}
            onPointerMove={(e) => move(e.clientX, e.currentTarget.getBoundingClientRect())}
            onPointerLeave={() => setHover(null)}
            onKeyDown={(e) => {
              const jump = e.shiftKey ? Math.ceil(n / 20) : 1;
              if (e.key === "ArrowLeft") setHover(Math.max(0, at - jump));
              else if (e.key === "ArrowRight") setHover(Math.min(n - 1, at + jump));
              else return;
              e.preventDefault();
            }}
            className="block touch-pan-y"
          >
            <defs>
              <clipPath id={clip}>
                <rect x={0} y={0} width={dataW} height={height - bottom} />
              </clipPath>
            </defs>
            {ticks.map((t) => (
              <g key={t}>
                <line x1={0} x2={dataW} y1={y(t)} y2={y(t)} stroke="var(--line)" strokeWidth={1} />
                {!tags.some((e) => Math.abs(e.y - y(t)) < 15) && (
                  <text x={plotW + 8} y={y(t) + 4} fontSize={11} fill="var(--muted)">
                    {format(t)}
                  </text>
                )}
              </g>
            ))}
            {dates.map(({ at: when, label }) => {
              const px = ((when - from) / span) * dataW;
              return px > 14 && px < dataW - 14 ? (
                <text key={when} x={px} y={height - 8} textAnchor="middle" fontSize={11} fill="var(--muted)">
                  {label}
                </text>
              ) : null;
            })}
            {marks.map((m) => {
              const i = times.findIndex((t) => t >= m.at.slice(0, 10));
              return i > 0 ? (
                <g key={m.label}>
                  <line x1={x(i)} x2={x(i)} y1={PAD.top} y2={PAD.top + plotH} stroke="var(--line-strong)" strokeWidth={1} />
                  <text x={x(i) - 6} y={PAD.top + 10} textAnchor="end" fontSize={11} fill="var(--muted)">
                    {m.label}
                  </text>
                </g>
              ) : null;
            })}
            <g clipPath={`url(#${clip})`}>
              {[...series].reverse().map((s) => (
                <g key={s.key}>
                  {s.fill && (
                    <path
                      d={`${path(s.values)}L${x(n - 1)},${y(zero ? 0 : lo)}L${x(0)},${y(zero ? 0 : lo)}Z`}
                      fill={s.color}
                      opacity={0.12}
                    />
                  )}
                  <path d={solid(s.values)} fill="none" stroke={s.color} strokeWidth={1.5} strokeLinejoin="round" />
                  {gappy && <path d={guessed(s.values)} fill="none" stroke={s.color} strokeWidth={1} strokeDasharray="2 4" opacity={0.6} />}
                </g>
              ))}
            </g>
            {tags.map(({ s, v, y: at }) => (
              <g key={s.key}>
                <rect x={plotW + 4} y={at - 8} width={SCALE - 4} height={16} rx={2} fill={s === series[0] ? s.color : "var(--raised)"} />
                <text x={plotW + 8} y={at + 4} fontSize={11} fontWeight={500} fill={s === series[0] ? "var(--ground)" : "var(--soft)"}>
                  {format(v)}
                </text>
              </g>
            ))}
            {hover !== null && (
              <g pointerEvents="none">
                <line x1={x(hover)} x2={x(hover)} y1={PAD.top} y2={PAD.top + plotH} stroke="var(--muted)" strokeWidth={1} strokeDasharray="3 3" />
                {series.map((s) => (
                  <circle key={s.key} cx={x(hover)} cy={y(s.values[hover])} r={3} fill={s.color} stroke="var(--ground)" strokeWidth={2} />
                ))}
              </g>
            )}
          </svg>
        )}
        {sealed && width > 0 && (
          <div
            className="seal-hatch absolute flex items-center justify-center border-l-2 border-seal"
            style={{ left: dataW, width: plotW - dataW, top: PAD.top, height: plotH }}
          >
            {sealed.content}
          </div>
        )}
      </div>
    </figure>
  );
}

/** Year-by-year returns, strategy beside benchmark. */
export function YearBars({
  rows,
  names,
}: {
  rows: { year: number; strategy: number; benchmark: number }[];
  names: [string, string];
}) {
  const [ref, width] = useSize<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const height = 220;
  const all = rows.flatMap((r) => [r.strategy, r.benchmark, 0]);
  const hi = Math.max(...all);
  const lo = Math.min(...all);
  const plotH = height - 34;
  const y = (v: number) => 8 + ((hi - v) / (hi - lo || 1)) * plotH;
  const left = 46;
  const slot = (width - left) / Math.max(rows.length, 1);
  const bar = Math.min(11, Math.max(2, (slot - 6) / 2));
  const shown = hover === null ? null : rows[hover];
  const every = Math.ceil(34 / Math.max(slot, 1));
  return (
    <figure>
      <figcaption className="mb-1 flex justify-between text-body text-soft">
        <span className="flex gap-5">
          {names.map((n, i) => (
            <span key={n} className="inline-flex items-center gap-2">
              <span aria-hidden className="size-2.5 rounded-[2px]" style={{ background: i ? "var(--muted)" : "var(--strategy)" }} />
              {n}
              {shown && <b className="font-medium text-ink">{pct(i ? shown.benchmark : shown.strategy)}</b>}
            </span>
          ))}
        </span>
        <span className="text-muted">{shown?.year ?? ""}</span>
      </figcaption>
      <div ref={ref} style={{ height }}>
        {width > 0 && (
          <svg width={width} height={height} role="img" aria-label="Return in each calendar year" onPointerLeave={() => setHover(null)}>
            {niceTicks(lo, hi, 4).map((t) => (
              <g key={t}>
                <line x1={left} x2={width} y1={y(t)} y2={y(t)} stroke={t === 0 ? "var(--line-strong)" : "var(--line)"} />
                <text x={left - 8} y={y(t) + 4} textAnchor="end" fontSize={11} fill="var(--muted)">
                  {pct(t, 0)}
                </text>
              </g>
            ))}
            {rows.map((r, i) => {
              const cx = left + slot * (i + 0.5);
              return (
                <g key={r.year} onPointerEnter={() => setHover(i)}>
                  <rect x={cx - slot / 2} y={0} width={slot} height={height} fill={hover === i ? "var(--raised)" : "transparent"} opacity={0.6} />
                  {[r.strategy, r.benchmark].map((v, k) => (
                    <rect
                      key={k}
                      x={k ? cx + 1 : cx - bar - 1}
                      width={bar}
                      y={Math.min(y(v), y(0))}
                      height={Math.max(1, Math.abs(y(v) - y(0)))}
                      rx={Math.min(2, bar / 3)}
                      fill={k ? "var(--muted)" : "var(--strategy)"}
                    />
                  ))}
                  {i % every === 0 && (
                    <text x={cx} y={height - 6} textAnchor="middle" fontSize={11} fill="var(--muted)">
                      {slot > 34 ? r.year : `'${String(r.year).slice(2)}`}
                    </text>
                  )}
                </g>
              );
            })}
          </svg>
        )}
      </div>
    </figure>
  );
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** Monthly returns. Every cell prints its number, so shading is only a guide. */
export function MonthGrid({ rows }: { rows: { year: number; month: number; strategy: number }[] }) {
  const years = [...new Set(rows.map((r) => r.year))].sort((a, b) => b - a);
  const by = new Map(rows.map((r) => [`${r.year}-${r.month}`, r.strategy]));
  const scale = Math.max(0.01, ...rows.map((r) => Math.abs(r.strategy)).sort((a, b) => a - b).slice(0, Math.ceil(rows.length * 0.95)).slice(-1));
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] border-separate border-spacing-[2px] text-center text-meta">
        <thead className="text-muted">
          <tr>
            <th className="w-12 text-left font-medium">Year</th>
            {MONTHS.map((m) => (
              <th key={m} className="font-medium">
                {m}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {years.map((year) => (
            <tr key={year}>
              <th className="text-left font-medium text-soft">{year}</th>
              {MONTHS.map((_, i) => {
                const v = by.get(`${year}-${i + 1}`);
                if (v === undefined) return <td key={i} />;
                const strength = Math.min(1, Math.abs(v) / scale) * 55;
                return (
                  <td
                    key={i}
                    className="rounded-[3px] py-1"
                    style={{
                      background: `color-mix(in srgb, var(--${v >= 0 ? "up" : "down"}) ${strength.toFixed(0)}%, var(--panel))`,
                    }}
                  >
                    {Math.abs(v) < 0.0005 ? "0" : pct(v)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Tiny shape of a series. Decorative: the numbers sit beside it. */
export function Spark({ values, className, tint = "var(--strategy)" }: { values: number[]; className?: string; tint?: string }) {
  if (values.length < 2) return <span className={cn("inline-block h-6 w-24", className)} />;
  const lo = Math.min(...values);
  const span = Math.max(...values) - lo || 1;
  const d = values
    .map((v, i) => `${i ? "L" : "M"}${((i / (values.length - 1)) * 96).toFixed(1)},${(22 - ((v - lo) / span) * 20).toFixed(1)}`)
    .join("");
  return (
    <svg viewBox="0 0 96 24" preserveAspectRatio="none" aria-hidden className={cn("h-6 w-24", className)}>
      <path d={d} fill="none" stroke={tint} strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

/** Every idea a search tried, against the best score luck alone would reach. */
export function LuckChart({ sharpes, luck }: { sharpes: number[]; luck: number }) {
  const [ref, width] = useSize<HTMLDivElement>();
  const height = 170;
  const lo = Math.min(0, ...sharpes);
  const hi = Math.max(luck, ...sharpes) * 1.05;
  const x = (v: number) => 8 + ((v - lo) / (hi - lo || 1)) * Math.max(0, width - 16);
  const base = height - 26;
  const bins = new Map<number, number>();
  return (
    <div ref={ref} style={{ height }}>
      {width > 0 && (
        <svg width={width} height={height} role="img" aria-label={`Scores of ${sharpes.length} ideas. Luck alone would reach about ${luck.toFixed(2)}.`}>
          <rect x={x(lo)} width={Math.max(0, x(luck) - x(lo))} y={0} height={base} fill="var(--raised)" opacity={0.55} />
          <line x1={x(luck)} x2={x(luck)} y1={0} y2={base} stroke="var(--warn)" strokeWidth={1.5} />
          <text x={x(luck) + (x(luck) > width - 170 ? -8 : 8)} textAnchor={x(luck) > width - 170 ? "end" : "start"} y={14} fontSize={12} fill="var(--warn)">
            Luck reaches {luck.toFixed(2)}
          </text>
          {[...sharpes]
            .sort((a, b) => a - b)
            .map((s, i, sorted) => {
              const slot = Math.round(x(s) / 10);
              const level = bins.get(slot) ?? 0;
              bins.set(slot, level + 1);
              const best = i === sorted.length - 1;
              return (
                <circle
                  key={i}
                  cx={slot * 10}
                  cy={base - 7 - level * 11}
                  r={best ? 5 : 4}
                  fill={best ? "var(--strategy)" : "var(--muted)"}
                />
              );
            })}
          <line x1={0} x2={width} y1={base} y2={base} stroke="var(--line-strong)" />
          {niceTicks(lo, hi, 6).map((t) => (
            <text key={t} x={x(t)} y={height - 8} textAnchor="middle" fontSize={11} fill="var(--muted)">
              {t.toFixed(1)}
            </text>
          ))}
        </svg>
      )}
    </div>
  );
}

/** A 5 to 95 percent range with its middle, optionally showing where things stand now. */
export function RangeStrip({ low, mid, high, now, format }: { low: number; mid: number; high: number; now?: number; format: (v: number) => string }) {
  const a = Math.min(low, now ?? low);
  const b = Math.max(high, now ?? high);
  const at = (v: number) => `${(((v - a) / (b - a || 1)) * 100).toFixed(2)}%`;
  return (
    <div>
      <div className="relative h-5">
        <div className="absolute inset-x-0 top-1/2 h-px bg-line" />
        <div className="absolute top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-strategy/35" style={{ left: at(low), right: `calc(100% - ${at(high)})` }} />
        <div className="absolute top-1/2 h-3.5 w-0.5 -translate-y-1/2 bg-strategy" style={{ left: at(mid) }} />
        {now !== undefined && (
          <div className="absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-panel bg-ink" style={{ left: at(now) }} />
        )}
      </div>
      <div className="flex justify-between text-meta text-muted">
        <span>{format(low)}</span>
        <span>{format(mid)} typical</span>
        <span>{format(high)}</span>
      </div>
    </div>
  );
}

/** Simulated future: the middle half and the middle nine tenths, in one hue, with the median drawn. */
export function FanChart({
  fan,
  start,
  floor,
  format,
}: {
  fan: { month: number; p05: number; p25: number; p50: number; p75: number; p95: number }[];
  start: number;
  floor: number;
  format: (v: number) => string;
}) {
  const [ref, width] = useSize<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const height = 250;
  const n = fan.length;
  const lo = Math.min(...fan.map((f) => f.p05 * start), start * 0.95);
  const hi = Math.max(...fan.map((f) => f.p95 * start), start * 1.05);
  const pad = (hi - lo) * 0.06;
  const showFloor = floor > lo - (hi - lo) * 0.35;
  const min = showFloor ? Math.min(lo, floor) - pad : lo - pad;
  const max = hi + pad;
  const plotW = Math.max(0, width - PAD.left - PAD.right);
  const plotH = height - PAD.top - PAD.bottom;
  const x = (i: number) => PAD.left + (i / (n - 1)) * plotW;
  const y = (v: number) => PAD.top + plotH * (1 - (v - min) / (max - min));
  const line = (key: "p05" | "p25" | "p50" | "p75" | "p95", back = false) => {
    const pts = fan.map((f, i) => `${x(i).toFixed(1)},${y(f[key] * start).toFixed(1)}`);
    return (back ? pts.reverse() : pts).join("L");
  };
  const at = hover ?? n - 1;
  const f = fan[at];
  return (
    <figure>
      <figcaption className="mb-1 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 text-body">
        <span className="flex flex-wrap gap-x-5 text-soft">
          <span className="inline-flex items-center gap-2">
            <span aria-hidden className="h-[3px] w-4 rounded-full bg-strategy" /> Middle <b className="font-medium text-ink">{format(f.p50 * start)}</b>
          </span>
          <span className="inline-flex items-center gap-2">
            <span aria-hidden className="h-3 w-4 rounded-[2px] bg-strategy/40" /> Half end between{" "}
            <b className="font-medium text-ink">
              {format(f.p25 * start)} and {format(f.p75 * start)}
            </b>
          </span>
          <span className="inline-flex items-center gap-2">
            <span aria-hidden className="h-3 w-4 rounded-[2px] bg-strategy/15" /> Nine in ten between{" "}
            <b className="font-medium text-ink">
              {format(f.p05 * start)} and {format(f.p95 * start)}
            </b>
          </span>
        </span>
        <span className="text-muted">{at === 0 ? "Today" : `After ${at} month${at > 1 ? "s" : ""}`}</span>
      </figcaption>
      <div ref={ref} style={{ height }}>
        {width > 0 && (
          <svg
            width={width}
            height={height}
            role="img"
            tabIndex={0}
            aria-label="Range of simulated outcomes over the next year. Use the left and right arrow keys to read values."
            className="block touch-pan-y"
            onPointerMove={(e) => {
              const i = Math.round(((e.clientX - e.currentTarget.getBoundingClientRect().left - PAD.left) / Math.max(plotW, 1)) * (n - 1));
              setHover(Math.min(n - 1, Math.max(0, i)));
            }}
            onPointerLeave={() => setHover(null)}
            onKeyDown={(e) => {
              if (e.key === "ArrowLeft") setHover(Math.max(0, at - 1));
              else if (e.key === "ArrowRight") setHover(Math.min(n - 1, at + 1));
              else return;
              e.preventDefault();
            }}
          >
            {niceTicks(min, max, 5).map((t) => (
              <g key={t}>
                <line x1={PAD.left} x2={PAD.left + plotW} y1={y(t)} y2={y(t)} stroke="var(--line)" />
                <text x={PAD.left - 10} y={y(t) + 4} textAnchor="end" fontSize={11} fill="var(--muted)">
                  {format(t)}
                </text>
              </g>
            ))}
            <path d={`M${line("p95")}L${line("p05", true)}Z`} fill="var(--strategy)" opacity={0.15} />
            <path d={`M${line("p75")}L${line("p25", true)}Z`} fill="var(--strategy)" opacity={0.28} />
            <line x1={PAD.left} x2={PAD.left + plotW} y1={y(start)} y2={y(start)} stroke="var(--line-strong)" />
            {showFloor && (
              <g>
                <line x1={PAD.left} x2={PAD.left + plotW} y1={y(floor)} y2={y(floor)} stroke="var(--down)" strokeWidth={1.5} />
                <text x={PAD.left + 6} y={y(floor) - 6} fontSize={11} fill="var(--down)">
                  Floor
                </text>
              </g>
            )}
            <path d={`M${line("p50")}`} fill="none" stroke="var(--strategy)" strokeWidth={2} strokeLinejoin="round" />
            {hover !== null && (
              <g pointerEvents="none">
                <line x1={x(at)} x2={x(at)} y1={PAD.top} y2={PAD.top + plotH} stroke="var(--soft)" />
                <circle cx={x(at)} cy={y(f.p50 * start)} r={4} fill="var(--strategy)" stroke="var(--ground)" strokeWidth={2} />
              </g>
            )}
            {fan.map((_, i) =>
              i % 3 === 0 ? (
                <text key={i} x={x(i)} y={height - 8} textAnchor={i === 0 ? "start" : i === n - 1 ? "end" : "middle"} fontSize={11} fill="var(--muted)">
                  {i === 0 ? "Today" : `${i} months`}
                </text>
              ) : null,
            )}
          </svg>
        )}
      </div>
    </figure>
  );
}
