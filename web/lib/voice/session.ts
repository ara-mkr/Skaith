import { ClapDetector, SpeechGate, isEcho, sentences } from "./detect.ts";

export type Mode = "off" | "waiting" | "listening" | "understanding" | "thinking" | "speaking";

export interface VoiceView {
  mode: Mode;
  /** The microphone is open right now. */
  live: boolean;
  /** Claps and the name are being listened for. */
  always: boolean;
  /** The last words that were understood. */
  heard: string;
  problem: string;
}

export interface Parts {
  /** Open the microphone and pass on every piece of sound. Rejects with a sentence to show. */
  open: (onFrame: (frame: Float32Array) => void) => Promise<void>;
  close: () => void;
  hear: (sound: Float32Array) => Promise<{ text: string; called: boolean; rest: string }>;
  /** Send the words to the coach and wait for what it says. */
  ask: (text: string) => Promise<string>;
  /** Play sentences in order. Resolves when finished or stopped. */
  speak: (parts: string[]) => Promise<void>;
  hush: () => void;
  beep: () => void;
}

const GIVE_UP = 350; // pieces of 20 ms with nothing said: 7 seconds
const DEAF = 12; // pieces to ignore after our own beep

/** Decides when to listen, think and talk. Holds sound only until it has been turned into words. */
export class VoiceSession {
  view: VoiceView = { mode: "off", live: false, always: false, heard: "", problem: "" };
  private claps = new ClapDetector();
  private gate = new SpeechGate();
  private quiet = 0;
  private deaf = 0;
  private turn = 0; // goes up whenever what is going on is abandoned
  private saying = "";
  private checking = false;

  private readonly parts: Parts;
  private readonly show: (view: VoiceView) => void;

  constructor(parts: Parts, show: (view: VoiceView) => void) {
    this.parts = parts;
    this.show = show;
  }

  private set(change: Partial<VoiceView>) {
    this.view = { ...this.view, ...change };
    this.show(this.view);
  }

  private async openMic(): Promise<boolean> {
    if (this.view.live) return true;
    try {
      await this.parts.open((frame) => this.frame(frame));
      this.set({ live: true, problem: "" });
      return true;
    } catch (e) {
      this.set({ mode: "off", live: false, always: false, problem: e instanceof Error ? e.message : "The microphone could not be used" });
      return false;
    }
  }

  /** Button or shortcut: listen now, or stop whatever is going on. */
  async press() {
    const busy = this.view.mode !== "off" && this.view.mode !== "waiting";
    if (busy) return this.stop();
    if (await this.openMic()) this.listen();
  }

  /** Switch listening for claps and the name on or off. */
  async setAlways(on: boolean) {
    if (!on) return this.shutDown();
    if (!(await this.openMic())) return;
    this.set({ always: true });
    if (this.view.mode === "off") this.wait();
  }

  /** Escape: stop talking or listening, and go back to rest. */
  stop() {
    this.turn += 1;
    this.parts.hush();
    this.wait();
  }

  /** One click that closes the microphone for good. */
  shutDown() {
    this.turn += 1;
    this.parts.hush();
    this.parts.close();
    this.gate.reset();
    this.set({ mode: "off", live: false, always: false });
  }

  private wait() {
    if (!this.view.always) {
      this.parts.close();
      this.gate.reset();
      this.set({ mode: "off", live: false });
      return;
    }
    this.claps = new ClapDetector();
    this.gate = new SpeechGate({ pause: 700, longest: 15_000 });
    this.set({ mode: "waiting" });
  }

  private listen() {
    this.turn += 1;
    this.quiet = 0;
    this.deaf = DEAF;
    this.gate = new SpeechGate({ pause: 1_000 });
    this.set({ mode: "listening", heard: "", problem: "" });
    this.parts.beep();
  }

  /** Every 20 ms of sound while the microphone is open. */
  private frame(frame: Float32Array) {
    if (this.deaf > 0) {
      this.deaf -= 1;
      return;
    }
    const { mode } = this.view;
    if (mode === "waiting") {
      if (this.claps.push(frame)) return this.listen();
      const got = this.gate.push(frame);
      if (got.kind === "ended") void this.checkName(got.sound);
    } else if (mode === "listening") {
      const got = this.gate.push(frame);
      this.quiet = got.kind === "quiet" ? this.quiet + 1 : 0;
      if (got.kind === "ended") void this.understand(got.sound);
      else if (this.quiet > GIVE_UP) {
        this.set({ problem: "I did not hear anything" });
        this.wait();
      }
    } else if (mode === "speaking" && this.gate.push(frame).kind === "started") {
      // Interrupted. Stop at once and keep what has been said so far.
      this.turn += 1;
      this.parts.hush();
      this.quiet = 0;
      this.set({ mode: "listening", heard: "" });
    }
  }

  private async checkName(sound: Float32Array) {
    if (this.checking) return;
    this.checking = true;
    const turn = this.turn;
    try {
      const got = await this.parts.hear(sound);
      if (turn !== this.turn || this.view.mode !== "waiting" || !got.called) return;
      if (got.rest) await this.answer(got.rest);
      else this.listen();
    } catch (e) {
      this.fail(e);
    } finally {
      this.checking = false;
    }
  }

  private async understand(sound: Float32Array) {
    const turn = ++this.turn;
    const interrupted = this.saying;
    this.saying = "";
    this.set({ mode: "understanding" });
    try {
      const got = await this.parts.hear(sound);
      if (turn !== this.turn) return;
      const text = got.called && got.rest ? got.rest : got.text;
      if (!text || (interrupted && isEcho(text, interrupted))) {
        if (!text) this.set({ problem: "I did not catch that" });
        return this.wait();
      }
      await this.answer(text);
    } catch (e) {
      if (turn === this.turn) this.fail(e);
    }
  }

  private async answer(text: string) {
    const turn = ++this.turn;
    this.set({ mode: "thinking", heard: text, problem: "" });
    try {
      const reply = await this.parts.ask(text);
      if (turn !== this.turn) return;
      this.saying = reply;
      this.gate = new SpeechGate({ pause: 1_000, strict: true });
      this.set({ mode: "speaking" });
      await this.parts.speak(sentences(reply));
      if (turn !== this.turn) return;
      this.saying = "";
      this.wait();
    } catch (e) {
      if (turn === this.turn) this.fail(e);
    }
  }

  private fail(e: unknown) {
    this.set({ problem: e instanceof Error ? e.message : "Voice stopped working" });
    this.wait();
  }
}
