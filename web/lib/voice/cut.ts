import { RATE } from "./detect.ts";

const SHORTEST = 12 * RATE;
const LONGEST = 25 * RATE; // the engine hears up to 30 seconds at once
const SCRAP = 4 * RATE; // from less than this the speech model makes up a sentence

/** Cuts talk that never stops into pieces, at a quiet moment when there is one. */
export class Cutter {
  private kept: Float32Array[] = [];
  private have = 0;
  private loud = 0; // how loud it is on average
  private top = 0;
  private hush = 0; // quiet samples in a row

  /** Feed one piece of sound. Gives back a whole one when it is time to. */
  push(frame: Float32Array): Float32Array | null {
    let sum = 0;
    for (const v of frame) sum += v * v;
    const level = Math.sqrt(sum / frame.length);
    this.loud += (level - this.loud) * 0.01;
    this.top = Math.max(this.top, level);
    this.hush = level < this.loud * 0.35 ? this.hush + frame.length : 0;
    this.kept.push(frame);
    this.have += frame.length;
    const breath = this.have >= SHORTEST && this.hush >= RATE * 0.16;
    return breath || this.have >= LONGEST ? this.flush() : null;
  }

  /** What is left. Nothing when it was silent or only a scrap. */
  flush(): Float32Array | null {
    const silent = this.top < 0.002 || this.have < SCRAP;
    const sound = new Float32Array(silent ? 0 : this.have);
    let at = 0;
    if (!silent)
      for (const f of this.kept) {
        sound.set(f, at);
        at += f.length;
      }
    this.kept = [];
    this.have = this.hush = this.top = 0;
    return silent ? null : sound;
  }
}
