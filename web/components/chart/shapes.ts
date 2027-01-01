import type {
  AutoscaleInfo,
  IChartApi,
  IPrimitivePaneRenderer,
  IPrimitivePaneView,
  ISeriesApi,
  ISeriesPrimitive,
  Logical,
  SeriesAttachedParameter,
  SeriesType,
  Time,
} from "lightweight-charts";
import type { BarItem, Drawing } from "@/lib/api";
import { price as fmtPrice } from "@/lib/format";

/** A line for something real: a holding's price, stop or target. */
export interface PlanLine {
  price: number;
  label: string;
  tone: "entry" | "stop" | "target";
}

/** The tokens --up, --down, --series-1, --ink and --overlay. A canvas cannot read them by name. */
const COLOR = { up: "#1ac98a", down: "#f6505f", line: "#6aa5d8", ink: "#eef1f6", chip: "#182030" };
const FONT = "500 11px -apple-system, system-ui, sans-serif";

/** Position of a moment on the chart, also between and beyond bars. */
export function indexAt(bars: BarItem[], time: number): number {
  let lo = 0;
  let hi = bars.length - 1;
  if (hi < 1 || time <= bars[0].time) return 0;
  if (time >= bars[hi].time) return hi;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (bars[mid].time <= time) lo = mid;
    else hi = mid;
  }
  return lo + (time - bars[lo].time) / (bars[hi].time - bars[lo].time);
}

/** Paints checked drawings and the person's own plan on the price series. */
export class ShapeLayer implements ISeriesPrimitive<Time> {
  private chart: IChartApi | null = null;
  private series: ISeriesApi<SeriesType> | null = null;
  private redraw: (() => void) | null = null;
  private drawings: Drawing[] = [];
  private plan: PlanLine[] = [];
  private readonly view: IPrimitivePaneView;

  constructor(private readonly bars: BarItem[]) {
    const renderer: IPrimitivePaneRenderer = {
      draw: (target) =>
        target.useMediaCoordinateSpace(({ context, mediaSize }) => this.paint(context, mediaSize.width)),
    };
    this.view = { renderer: () => renderer, zOrder: () => "top" };
  }

  attached({ chart, series, requestUpdate }: SeriesAttachedParameter<Time>) {
    this.chart = chart as IChartApi;
    this.series = series as ISeriesApi<SeriesType>;
    this.redraw = requestUpdate;
  }

  detached() {
    this.chart = this.series = this.redraw = null;
  }

  show(drawings: Drawing[], plan: PlanLine[]) {
    this.drawings = drawings;
    this.plan = plan;
    this.redraw?.();
  }

  paneViews() {
    return [this.view];
  }

  /** Stretch the price axis so that a stop or a target is never off the screen. */
  autoscaleInfo(): AutoscaleInfo | null {
    const prices = this.plan.map((p) => p.price);
    for (const { shape } of this.drawings) if (shape.kind === "risk_reward") prices.push(shape.stop, shape.target);
    return prices.length ? { priceRange: { minValue: Math.min(...prices), maxValue: Math.max(...prices) } } : null;
  }

  private x(time: number): number | null {
    return this.chart?.timeScale().logicalToCoordinate(indexAt(this.bars, time) as Logical) ?? null;
  }

  private y(price: number): number | null {
    return this.series?.priceToCoordinate(price) ?? null;
  }

  private paint(ctx: CanvasRenderingContext2D, width: number) {
    ctx.save();
    ctx.font = FONT;
    ctx.textBaseline = "middle";
    for (const d of this.drawings) this.shape(ctx, width, d);
    for (const p of this.plan) {
      const y = this.y(p.price);
      if (y === null) continue;
      const color = p.tone === "stop" ? COLOR.down : p.tone === "target" ? COLOR.up : COLOR.ink;
      line(ctx, 0, y, width, y, color, 1, [2, 3]);
      chip(ctx, `${p.label} ${fmtPrice(p.price)}`, width - 6, y, color, "right");
    }
    ctx.restore();
  }

  private shape(ctx: CanvasRenderingContext2D, width: number, { shape: s }: Drawing) {
    if (s.kind === "level") {
      const y = this.y(s.price);
      if (y === null) return;
      const color = s.role === "support" ? COLOR.up : s.role === "resistance" ? COLOR.down : COLOR.line;
      line(ctx, 0, y, width, y, color, 1.5);
      chip(ctx, `${s.label || "Line"} ${fmtPrice(s.price)}`, 10, y, color, "left");
    } else if (s.kind === "zone") {
      const [top, bottom] = [this.y(s.top), this.y(s.bottom)];
      if (top === null || bottom === null) return;
      const from = s.start ? Math.max(0, this.x(s.start) ?? 0) : 0;
      ctx.fillStyle = "rgba(74, 155, 240, 0.14)";
      ctx.fillRect(from, top, width - from, bottom - top);
      line(ctx, from, top, width, top, COLOR.line, 1);
      line(ctx, from, bottom, width, bottom, COLOR.line, 1);
      if (s.label) chip(ctx, s.label, from + 10, (top + bottom) / 2, COLOR.line, "left");
    } else if (s.kind === "trend_line") {
      const [x1, y1, x2, y2] = [this.x(s.start), this.y(s.start_price), this.x(s.end), this.y(s.end_price)];
      if (x1 === null || y1 === null || x2 === null || y2 === null || x2 <= x1) return;
      const reach = s.extend ? Math.max(x2, width) : x2;
      line(ctx, x1, y1, reach, y1 + ((y2 - y1) / (x2 - x1)) * (reach - x1), COLOR.line, 1.5);
      dot(ctx, x1, y1, COLOR.line);
      dot(ctx, x2, y2, COLOR.line);
      if (s.label) chip(ctx, s.label, x1, y1 + (y2 < y1 ? 16 : -16), COLOR.line, "left");
    } else if (s.kind === "risk_reward") {
      const [entry, stop, target] = [this.y(s.entry), this.y(s.stop), this.y(s.target)];
      const last = this.bars.length ? this.x(this.bars[this.bars.length - 1].time) : null;
      if (entry === null || stop === null || target === null) return;
      const right = width - 8;
      const left = Math.min(Math.max(0, last ?? 0), right - 130);
      ctx.fillStyle = "rgba(26, 201, 138, 0.20)";
      ctx.fillRect(left, target, right - left, entry - target);
      ctx.fillStyle = "rgba(246, 80, 95, 0.20)";
      ctx.fillRect(left, entry, right - left, stop - entry);
      line(ctx, left, entry, right, entry, COLOR.ink, 1);
      chip(ctx, `Target ${fmtPrice(s.target)}`, left + 4, target + 10, COLOR.up, "left");
      chip(ctx, `Stop ${fmtPrice(s.stop)}`, left + 4, stop - 10, COLOR.down, "left");
    } else {
      const [x, y] = [this.x(s.time), this.y(s.price)];
      if (x === null || y === null) return;
      if (s.kind === "note") {
        dot(ctx, x, y, COLOR.line);
        chip(ctx, s.label, x + 8, y - 14, COLOR.line, "left");
        return;
      }
      const color = s.shape === "up" ? COLOR.up : s.shape === "down" ? COLOR.down : COLOR.line;
      if (s.shape === "dot") dot(ctx, x, y, color);
      else arrow(ctx, x, y, s.shape === "up" ? 1 : -1, color);
      if (s.label) chip(ctx, s.label, x + 9, y + (s.shape === "up" ? 14 : -14), color, "left");
    }
  }
}

function line(ctx: CanvasRenderingContext2D, x1: number, y1: number, x2: number, y2: number, color: string, width: number, dash: number[] = []) {
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.setLineDash(dash);
  ctx.beginPath();
  ctx.moveTo(x1, y1);
  ctx.lineTo(x2, y2);
  ctx.stroke();
  ctx.setLineDash([]);
}

function dot(ctx: CanvasRenderingContext2D, x: number, y: number, color: string) {
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.arc(x, y, 3.5, 0, Math.PI * 2);
  ctx.fill();
}

function arrow(ctx: CanvasRenderingContext2D, x: number, y: number, way: 1 | -1, color: string) {
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.moveTo(x, y + 3 * way);
  ctx.lineTo(x - 5, y + 12 * way);
  ctx.lineTo(x + 5, y + 12 * way);
  ctx.fill();
}

function chip(ctx: CanvasRenderingContext2D, text: string, x: number, y: number, color: string, side: "left" | "right") {
  const width = ctx.measureText(text).width + 10;
  const left = side === "left" ? x : x - width;
  y = Math.max(y, 52); // stay clear of the price legend
  ctx.fillStyle = COLOR.chip;
  ctx.fillRect(left, y - 8, width, 16);
  ctx.fillStyle = color;
  ctx.fillText(text, left + 5, y + 0.5);
}
