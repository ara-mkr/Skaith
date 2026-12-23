/** Hears claps and speech in 16 kHz sound. Plain arithmetic on pieces that are thrown away at once. */

export const RATE = 16_000;
export const FRAME = 320; // 20 ms
const BLOCK = 80; // 5 ms

/** Two short, sharp sounds with quiet around them. Speech, typing and music do not look like that. */
export class ClapDetector {
  private background = 1e-5;
  private before = 0;
  private now = 0; // blocks since the start
  private hit: { at: number; peak: number } | null = null;
  private claps: number[] = [];
  private busy = 0; // blocks of other sound lately

  /** Feed one piece. True once, a moment after the second clap. */
  push(frame: Float32Array): boolean {
    let heard = false;
    for (let i = 0; i + BLOCK <= frame.length; i += BLOCK) if (this.block(frame.subarray(i, i + BLOCK))) heard = true;
    return heard;
  }

  private block(x: Float32Array): boolean {
    this.now += 1;
    let energy = 0;
    let edges = 0;
    for (let i = 0; i < x.length; i++) {
      energy += x[i] * x[i];
      const d = i ? x[i] - x[i - 1] : 0;
      edges += d * d;
    }
    energy /= x.length;
    const bright = energy > 0 ? edges / x.length / energy : 0;
    const loud = energy > Math.max(4e-4, this.background * 25);

    if (this.hit) {
      const age = this.now - this.hit.at;
      if (age <= 2) this.hit.peak = Math.max(this.hit.peak, energy);
      else if (energy < this.hit.peak * 0.06) {
        this.clap(this.hit.at);
        this.hit = null;
      } else if (age > 20) {
        this.hit = null; // still loud after 100 ms: a voice or music, not a clap
        this.claps = [];
        this.busy = 60;
      }
    } else if (loud && energy > this.before * 5 && bright > 0.22) {
      this.hit = { at: this.now, peak: energy };
    } else if (loud) {
      this.busy = Math.min(60, this.busy + 2);
    }
    if (this.busy) this.busy -= 1;
    this.before = Math.max(energy, 1e-7);
    if (!this.hit) this.background += (energy - this.background) * (energy > this.background ? 0.004 : 0.05);

    // Wait for a short quiet, so that applause or a third clap does not count.
    const [first, second] = this.claps;
    if (second !== undefined && this.now - second > 50) {
      this.claps = [];
      const gap = second - first;
      return gap >= 24 && gap <= 160 && this.busy < 20;
    }
    if (this.claps.length === 1 && this.now - first > 170) this.claps = [];
    return false;
  }

  private clap(at: number) {
    const last = this.claps[this.claps.length - 1];
    if (last !== undefined && at - last < 16) return; // the room's echo of the same clap
    if (this.claps.length >= 2) this.claps = [-1e6, -1e6]; // applause: spoil this attempt
    else this.claps.push(at);
    if (this.claps[0] === -1e6) this.claps = [];
  }
}

export type Heard = { kind: "quiet" } | { kind: "started" } | { kind: "talking" } | { kind: "ended"; sound: Float32Array };

/** Finds where speech starts and stops, whatever the noise in the room. */
export class SpeechGate {
  private floor = 0.004;
  private recent: boolean[] = [];
  private kept: Float32Array[] = [];
  private talking = false;
  private silent = 0;
  private spoken = 0;

  private readonly options: { pause?: number; longest?: number; strict?: boolean };

  constructor(options: { pause?: number; longest?: number; strict?: boolean } = {}) {
    this.options = options;
  }

  push(frame: Float32Array): Heard {
    const { pause = 800, longest = 25_000, strict = false } = this.options;
    let sum = 0;
    for (const v of frame) sum += v * v;
    const level = Math.sqrt(sum / frame.length);
    // While the app itself is talking, some of its voice leaks into the microphone.
    const needed = strict ? Math.max(0.03, this.floor * 6) : Math.max(0.006, this.floor * 3);
    const loud = level > needed;
    if (!loud) this.floor += (level - this.floor) * (level < this.floor ? 0.2 : 0.01);
    this.floor = Math.min(this.floor, 0.05);
    this.recent = [...this.recent, loud].slice(strict ? -14 : -9);
    this.kept.push(frame);

    if (!this.talking) {
      const hits = this.recent.filter(Boolean).length;
      if (hits < (strict ? 10 : 5)) {
        if (this.kept.length > 25) this.kept.shift(); // half a second from before the first word
        return { kind: "quiet" };
      }
      this.talking = true;
      this.silent = 0;
      this.spoken = hits;
      return { kind: "started" };
    }
    this.silent = loud ? 0 : this.silent + 1;
    if (loud) this.spoken += 1;
    if (this.silent * 20 < pause && this.kept.length * 20 < longest) return { kind: "talking" };
    const sound = join(this.kept);
    const enough = this.spoken * 20 >= 160;
    this.reset();
    return enough ? { kind: "ended", sound } : { kind: "quiet" };
  }

  reset() {
    this.kept = [];
    this.recent = [];
    this.talking = false;
    this.silent = this.spoken = 0;
  }
}

function join(frames: Float32Array[]): Float32Array {
  const out = new Float32Array(frames.reduce((n, f) => n + f.length, 0));
  let at = 0;
  for (const f of frames) {
    out.set(f, at);
    at += f.length;
  }
  return out;
}

/** 16-bit samples, the form the engine reads. */
export function toPcm(sound: Float32Array): Int16Array {
  const out = new Int16Array(sound.length);
  for (let i = 0; i < sound.length; i++) out[i] = Math.max(-1, Math.min(1, sound[i])) * 32767;
  return out;
}

/** Cut an answer into sentences, so that the first can be heard while the rest is being made. */
export function sentences(text: string): string[] {
  return text
    .split(/(?<=[.!?])\s+(?=[A-Z0-9$"'])|\n+/)
    .flatMap((s) => s.match(/[^]{1,500}(?:\s|$)|[^]{1,500}/g) ?? [])
    .map((s) => s.trim())
    .filter((s) => /\w/.test(s));
}

/** Whether the microphone only picked up the app's own voice. */
export function isEcho(heard: string, saying: string): boolean {
  const words = (t: string) => t.toLowerCase().match(/[a-z']+/g) ?? [];
  const mine = new Set(words(saying));
  const got = words(heard);
  return got.length > 2 && got.filter((w) => mine.has(w)).length / got.length > 0.7;
}
