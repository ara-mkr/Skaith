"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Tabs } from "@/components/ui";
import { cn, pct, ratio } from "@/lib/format";
import { useWidth } from "@/lib/hooks";

/** One tested idea, ready to draw. */
export interface Shown {
  key: string;
  name: string;
  from: "model" | "textbook" | "generated";
  market: string;
  growth: number;
  fall: number;
  sharpe: number;
  winner: boolean;
}

type View = "map" | "rank" | "market" | "author" | "space" | "numbers";
type Measure = "growth" | "fall" | "sharpe";

const VIEWS: { id: View; label: string }[] = [
  { id: "map", label: "Risk and growth" },
  { id: "rank", label: "Ranking" },
  { id: "market", label: "By market" },
  { id: "author", label: "By author" },
  { id: "space", label: "3D" },
  { id: "numbers", label: "Numbers" },
];
const MEASURES: { id: Measure; label: string }[] = [
  { id: "sharpe", label: "Return for risk" },
  { id: "growth", label: "Growth" },
  { id: "fall", label: "Worst fall" },
];
const FROM: Record<Shown["from"], string> = { model: "Written by its models", textbook: "Textbook", generated: "Generated" };
const SAVED = "idea-view";
const SPECKS = 240;
const HEIGHT = 340;
const GOLDEN = 2.399963;
/** Textbook strategies. Its own colour, because the theme's other bright tones already mean something. */
const STEEL = "#7fa3b8";

const noise = (n: number) => {
  const s = Math.sin(n * 12.9898) * 43758.5453;
  return s - Math.floor(s);
};
const root = (v: number) => Math.sign(v) * Math.sqrt(Math.abs(v));

interface Seat {
  x: number;
  y: number;
  z: number;
  r: number;
  /** A ball of specks, a bar down to `base`, or an underline `long` pixels wide. */
  shape: "ball" | "bar" | "line";
  base: number;
  long: number;
}
interface Label {
  x: number;
  y: number;
  text: string;
  strong?: string;
  align?: "right" | "center";
}
interface Plan {
  seats: Seat[];
  labels: Label[];
  rules: number[];
  cells?: { x: number; y: number }[];
}

function planFor(view: View, by: Measure, ideas: Shown[], width: number): Plan {
  const left = 52;
  const right = width - 14;
  const top = 16;
  const bottom = HEIGHT - 40;
  const seat = (x: number, y: number, r: number, more: Partial<Seat> = {}): Seat => ({ x, y, z: 0, r, shape: "ball", base: 0, long: 0, ...more });
  const order = ideas.map((_, i) => i).sort((a, b) => ideas[b][by] - ideas[a][by]);
  const write = (v: number) => (by === "sharpe" ? ratio(v) : pct(v, 0));

  if (view === "rank") {
    const all = ideas.map((i) => i[by]);
    const lo = Math.min(0, ...all);
    const hi = Math.max(0.01, ...all);
    const y = (v: number) => bottom - ((v - lo) / (hi - lo)) * (bottom - top);
    const step = (right - left) / ideas.length;
    const seats: Seat[] = [];
    order.forEach((i, k) => (seats[i] = seat(left + (k + 0.5) * step, y(ideas[i][by]), Math.min(step * 0.34, 14), { shape: "bar", base: y(0) })));
    const marks = [lo, 0, hi / 2, hi].filter((v, k, a) => a.indexOf(v) === k);
    return { seats, rules: marks.map(y), labels: marks.map((v) => ({ x: left - 8, y: y(v), text: write(v), align: "right" as const })) };
  }

  if (view === "market" || view === "author") {
    const name = (i: Shown) => (view === "market" ? i.market : FROM[i.from]);
    const groups = [...new Set(ideas.map(name))].map((g) => ({ name: g, list: order.filter((i) => name(ideas[i]) === g) })).sort((a, b) => b.list.length - a.list.length);
    const cell = width / groups.length;
    const most = Math.max(...groups.map((g) => g.list.length));
    const gap = Math.min(Math.min(cell, HEIGHT - 70) / (2.2 * Math.sqrt(most)), 24);
    const seats: Seat[] = [];
    const labels: Label[] = [];
    groups.forEach((g, n) => {
      const cx = (n + 0.5) * cell;
      const cy = HEIGHT / 2 + 16;
      labels.push({ x: cx, y: Math.max(cy - gap * Math.sqrt(g.list.length) - gap - 18, 14), text: g.name, strong: String(g.list.length), align: "center" });
      g.list.forEach((i, k) => {
        const far = gap * Math.sqrt(k + 0.35);
        seats[i] = seat(cx + Math.cos(k * GOLDEN) * far, cy + Math.sin(k * GOLDEN) * far, gap * 0.7);
      });
    });
    return { seats, labels, rules: [] };
  }

  if (view === "numbers") {
    const cols = Math.max(3, Math.min(12, Math.floor(width / 92)));
    const lines = Math.ceil(ideas.length / cols);
    const [w, h] = [width / cols, Math.min((HEIGHT - 6) / lines, 52)];
    const most = Math.max(0.01, ...ideas.map((i) => Math.abs(i[by])));
    const seats: Seat[] = [];
    const cells: { x: number; y: number }[] = [];
    order.forEach((i, k) => {
      const [x, y] = [(k % cols) * w, Math.floor(k / cols) * h];
      cells[i] = { x, y };
      seats[i] = seat(x, y + Math.min(h - 3, 27), 1, { shape: "line", long: Math.max(2, (Math.abs(ideas[i][by]) / most) * (w - 18)) });
    });
    return { seats, labels: [], rules: [], cells };
  }

  const falls = Math.max(0.1, ...ideas.map((i) => i.fall)) * 1.04;
  const lo = Math.min(0, ...ideas.map((i) => i.growth));
  const hi = Math.max(0.05, ...ideas.map((i) => i.growth));
  if (view === "space") {
    const [a, b] = [Math.min(0, ...ideas.map((i) => i.sharpe)), Math.max(0.1, ...ideas.map((i) => i.sharpe))];
    return {
      seats: ideas.map((i) => seat((i.fall / falls) * 2 - 1, (root(i.growth) - root(lo)) / (root(hi) - root(lo)), i.winner ? 9 : 6, { z: 1 - ((i.sharpe - a) / (b - a)) * 2 })),
      labels: [],
      rules: [],
    };
  }
  const x = (v: number) => left + (v / falls) * (right - left);
  const y = (v: number) => bottom - ((root(v) - root(lo)) / (root(hi) - root(lo))) * (bottom - top);
  const marks = [lo < -0.02 ? lo : 0, 0, 0.05, 0.25, 0.5, 1].filter((v, k, all) => v <= hi && all.indexOf(v) === k && (v === 0 || Math.abs(y(v) - y(0)) > 18));
  const step = [0.05, 0.1, 0.2, 0.25].find((s) => falls / s <= 5) ?? 0.25;
  const across = [1, 2, 3, 4, 5].map((n) => n * step).filter((v) => v <= falls);
  return {
    seats: ideas.map((i) => seat(x(i.fall), y(i.growth), i.winner ? 9 : 6)),
    rules: marks.map(y),
    labels: [
      ...marks.map((v) => ({ x: left - 8, y: y(v), text: pct(v, 0), align: "right" as const })),
      ...across.map((v) => ({ x: x(v), y: bottom + 16, text: pct(v, 0), align: "center" as const })),
      { x: left, y: bottom + 16, text: "Worst fall" },
    ],
  };
}

/** One round of ideas, drawn however the reader likes. Each idea is a small cloud of points that moves to its new place. */
export function IdeaViews({ ideas, onOpen }: { ideas: Shown[]; onOpen: (key: string) => void }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const canvas = useRef<HTMLCanvasElement>(null);
  const specks = useRef(new Map<string, Float32Array>());
  const [view, setView] = useState<View>("map");
  const [by, setBy] = useState<Measure>("sharpe");
  const [turn, setTurn] = useState(-32);
  const [hover, setHover] = useState<number | null>(null);
  const spots = useRef<{ x: number; y: number; r: number }[]>([]);
  const drag = useRef<{ x: number; turn: number; moved: boolean } | null>(null);

  useEffect(() => {
    const saved = localStorage.getItem(SAVED);
    if (VIEWS.some((v) => v.id === saved)) setView(saved as View);
  }, []);
  const choose = (v: View) => {
    setView(v);
    setHover(null);
    localStorage.setItem(SAVED, v);
  };

  const plan = useMemo(() => (width > 0 && ideas.length ? planFor(view, by, ideas, width) : null), [view, by, ideas, width]);

  useEffect(() => {
    const c = canvas.current;
    const pen = c?.getContext("2d");
    if (!c || !pen || !plan) return;
    const scale = Math.min(window.devicePixelRatio || 1, 2);
    c.width = Math.round(width * scale);
    c.height = HEIGHT * scale;
    pen.setTransform(scale, 0, 0, scale, 0, 0);
    const css = getComputedStyle(c);
    const ink = (name: string) => css.getPropertyValue(name).trim();
    const paint = { model: ink("--strategy"), textbook: STEEL, generated: ink("--muted") };
    const line = ink("--line");
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    /* The 3D view is turned here; every other view is already in pixels. */
    const angle = (turn * Math.PI) / 180;
    const side = Math.min(width * 0.3, 250);
    const place = (x: number, y: number, z: number): [number, number, number] => {
      const [px, pz] = [x * Math.cos(angle) + z * Math.sin(angle), -x * Math.sin(angle) + z * Math.cos(angle)];
      const s = 3.6 / (3.6 - pz);
      return [width / 2 + px * side * s, HEIGHT - 100 + pz * 44 * s - y * 190 * s, s];
    };
    const deep = view === "space";
    const seats = plan.seats.map((s) => {
      if (!deep) return s;
      const [x, y, size] = place(s.x, s.y, s.z);
      return { ...s, x, y, r: s.r * size, base: place(s.x, 0, s.z)[1] };
    });
    spots.current = seats.map((s) => ({ x: s.shape === "line" ? s.x + 30 : s.x, y: s.shape === "line" ? s.y - 12 : s.y, r: s.shape === "ball" ? s.r + 6 : 20 }));

    const alive = new Set(ideas.map((i) => i.key));
    for (const key of specks.current.keys()) if (!alive.has(key)) specks.current.delete(key);
    ideas.forEach((idea, i) => {
      if (specks.current.has(idea.key)) return;
      const start = new Float32Array(SPECKS * 4);
      for (let k = 0; k < SPECKS; k++) start.set([noise(i * 7 + k) * width, noise(i * 13 + k * 3) * HEIGHT, 0, 0], k * 4);
      specks.current.set(idea.key, start);
    });

    const goal = (s: Seat, k: number, id: number): [number, number, number] => {
      if (s.shape === "bar") {
        const edge = k % 4 === 0;
        const v = edge ? 1 : noise(id * 31 + k);
        return [s.x + (noise(id + k * 17) - 0.5) * 2 * s.r, s.base + (s.y - s.base) * v, edge ? 1 : 0.35 + v * 0.35];
      }
      if (s.shape === "line") return [s.x + noise(id * 31 + k) * s.long, s.y + (k % 2), 0.85];
      if (deep && k % 6 === 0) return [s.x, s.base + (s.y - s.base) * noise(id + k * 5), 0.4];
      const up = 1 - (2 * (k + 0.5)) / SPECKS;
      const ring = Math.sqrt(1 - up * up);
      const [nx, nz] = [Math.cos(k * GOLDEN) * ring, Math.sin(k * GOLDEN) * ring];
      const lit = Math.max(0, up * 0.62 - nx * 0.52 + nz * 0.59);
      return [s.x + nx * s.r, s.y - up * s.r, nz < -0.1 ? 0.25 : 0.4 + lit * 0.6];
    };

    let frame = 0;
    let then = performance.now();
    const draw = (now: number) => {
      const dt = Math.min((now - then) / 1000, 1 / 30);
      then = now;
      let busy = false;
      pen.clearRect(0, 0, width, HEIGHT);
      pen.strokeStyle = line;
      pen.lineWidth = 1;
      plan.rules.forEach((y) => {
        pen.beginPath();
        pen.moveTo(52, Math.round(y) + 0.5);
        pen.lineTo(width - 14, Math.round(y) + 0.5);
        pen.stroke();
      });
      if (deep)
        for (let g = -4; g <= 4; g++)
          for (const [a, b] of [
            [place(g / 4, 0, -1), place(g / 4, 0, 1)],
            [place(-1, 0, g / 4), place(1, 0, g / 4)],
          ]) {
            pen.beginPath();
            pen.moveTo(a[0], a[1]);
            pen.lineTo(b[0], b[1]);
            pen.stroke();
          }
      ideas.forEach((idea, i) => {
        const at = specks.current.get(idea.key);
        const s = seats[i];
        if (!at || !s) return;
        pen.fillStyle = paint[idea.from];
        for (let k = 0; k < SPECKS; k++) {
          const [gx, gy, a] = goal(s, k, i);
          const o = k * 4;
          if (still) {
            at[o] = gx;
            at[o + 1] = gy;
          } else {
            const stiff = 45 + noise(k * 3 + i) * 90;
            const drag = 1.7 * Math.sqrt(stiff);
            for (const [axis, to] of [
              [0, gx],
              [1, gy],
            ]) {
              at[o + 2 + axis] += ((to - at[o + axis]) * stiff - at[o + 2 + axis] * drag) * dt;
              at[o + axis] += at[o + 2 + axis] * dt;
              if (Math.abs(to - at[o + axis]) > 0.15 || Math.abs(at[o + 2 + axis]) > 1) busy = true;
            }
          }
          pen.globalAlpha = a;
          pen.fillRect(at[o] - 0.65, at[o + 1] - 0.65, 1.3, 1.3);
        }
        pen.globalAlpha = 1;
        if ((idea.winner || hover === i) && s.shape === "ball") {
          pen.strokeStyle = hover === i ? paint[idea.from] : ink("--ink");
          pen.beginPath();
          pen.arc(s.x, s.y, s.r + 4, 0, 7);
          pen.stroke();
          pen.strokeStyle = line;
        }
      });
      if (busy) frame = requestAnimationFrame(draw);
    };
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, [plan, ideas, width, view, turn, hover]);

  const find = (e: React.PointerEvent) => {
    const box = e.currentTarget.getBoundingClientRect();
    const [x, y] = [e.clientX - box.left, e.clientY - box.top];
    let best: number | null = null;
    let near = Infinity;
    spots.current.forEach((s, i) => {
      const far = view === "rank" ? Math.abs(s.x - x) : Math.hypot(s.x - x, s.y - y);
      if (far < near && far <= (view === "rank" ? 12 : s.r)) [near, best] = [far, i];
    });
    return best;
  };
  const sorted = view === "rank" || view === "numbers";
  const shown = hover === null ? null : ideas[hover];

  return (
    <figure>
      <div className="mb-4 flex flex-wrap items-center gap-x-5 gap-y-2">
        <Tabs value={view} label="How to show the ideas" onChange={choose} options={VIEWS} />
        {sorted && <Tabs value={by} label="Sort by" onChange={setBy} options={MEASURES} />}
        {view === "space" && (
          <label className="flex items-center gap-2 text-[13px] text-soft">
            Turn it
            <input type="range" min={-180} max={180} value={turn} onChange={(e) => setTurn(Number(e.target.value))} className="w-36 accent-ink" />
          </label>
        )}
      </div>
      <figcaption className="mb-2 flex min-h-5 flex-wrap justify-between gap-x-6 text-[13px] text-soft">
        <span className="flex flex-wrap gap-x-5">
          {(["model", "textbook", "generated"] as const).map((f) => (
            <span key={f} className="inline-flex items-center gap-2">
              <span aria-hidden className={cn("size-2.5 rounded-full", f === "model" ? "bg-strategy" : f === "textbook" ? "bg-[#7fa3b8]" : "bg-muted")} /> {FROM[f]}
            </span>
          ))}
          {!sorted && (
            <span className="inline-flex items-center gap-2">
              <span aria-hidden className="size-2.5 rounded-full border border-ink" /> Won its market
            </span>
          )}
        </span>
        <span className="text-ink">{shown ? `${shown.name}: ${pct(shown.growth)} a year, worst fall ${pct(shown.fall, 0)}, Sharpe ${ratio(shown.sharpe)}` : ""}</span>
      </figcaption>
      <div
        ref={ref}
        className={cn("relative touch-pan-y overflow-hidden", view === "space" ? "cursor-grab" : hover !== null && "cursor-pointer")}
        style={{ height: HEIGHT }}
        onPointerDown={(e) => {
          drag.current = { x: e.clientX, turn, moved: false };
          if (view === "space") e.currentTarget.setPointerCapture(e.pointerId);
        }}
        onPointerMove={(e) => {
          const d = drag.current;
          if (d && view === "space" && Math.abs(e.clientX - d.x) > 3) {
            d.moved = true;
            setTurn(((((d.turn + (e.clientX - d.x) * 0.4 + 180) % 360) + 360) % 360) - 180);
          } else if (!d) setHover(find(e));
        }}
        onPointerUp={(e) => {
          const i = find(e);
          if (!drag.current?.moved && i !== null) onOpen(ideas[i].key);
          drag.current = null;
        }}
        onPointerCancel={() => (drag.current = null)}
        onPointerLeave={() => setHover(null)}
      >
        <canvas ref={canvas} role="img" aria-label={`${ideas.length} tested ideas. The table below lists them.`} className="absolute inset-0 size-full" />
        {plan?.labels.map((l) => (
          <span
            key={`${l.text}${l.x}`}
            aria-hidden
            className={cn("pointer-events-none absolute text-[11.5px] whitespace-nowrap text-muted", l.align === "right" ? "-translate-x-full" : l.align === "center" && "-translate-x-1/2", "-translate-y-1/2")}
            style={{ left: l.x, top: l.y }}
          >
            {l.strong && <span className="mr-1.5 text-base font-medium text-ink">{l.strong}</span>}
            {l.text}
          </span>
        ))}
        {view === "space" && (
          <p aria-hidden className="pointer-events-none absolute bottom-0 left-0 text-[11.5px] text-muted">
            Up is growth. Across is worst fall. Back is return for risk.
          </p>
        )}
        {plan?.cells &&
          ideas.map((i, k) => (
            <span
              key={i.key}
              aria-hidden
              className={cn(
                "pointer-events-none absolute top-0 left-0 text-[15px] transition-transform duration-700 ease-out motion-reduce:transition-none",
                i.from === "model" ? "text-strategy" : i.from === "textbook" ? "text-[#7fa3b8]" : "text-soft",
              )}
              style={{ transform: `translate(${plan.cells?.[k]?.x ?? 0}px, ${plan.cells?.[k]?.y ?? 0}px)` }}
            >
              {by === "sharpe" ? ratio(i.sharpe) : pct(i[by])}
            </span>
          ))}
      </div>
    </figure>
  );
}
