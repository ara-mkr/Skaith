import { API_URL, ApiError } from "@/lib/api";
import { Cutter } from "@/lib/voice/cut";
import { toPcm } from "@/lib/voice/detect";

export interface Heard {
  id: string;
  show: string;
  at: string;
  text: string;
  heard_at: string;
}

interface Listener {
  heard: (piece: Heard) => void;
  ended: () => void;
  problem: (text: string) => void;
}

/** Only Chrome and its relatives let a page hear another tab. */
export const canShareSound = () => typeof navigator !== "undefined" && /Chrome\//.test(navigator.userAgent) && !!navigator.mediaDevices?.getDisplayMedia;

const MOST_WAITING = 4;

/**
 * The sound of a tab the person picks in the browser's own prompt. It goes to the engine on this computer in short pieces
 * and is not kept. `stop` ends the sharing as well.
 */
export class TabSound {
  private context: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private nodes: AudioNode[] = [];
  private cutter = new Cutter();
  private waiting: Float32Array[] = [];
  private sending = false;
  private over = false;
  private readonly name: string;
  private readonly on: Listener;

  constructor(name: string, on: Listener) {
    this.name = name;
    this.on = on;
  }

  async start(): Promise<void> {
    try {
      // The browser asks for the picture too. It is never looked at.
      this.stream = await navigator.mediaDevices.getDisplayMedia({
        video: true,
        audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
        selfBrowserSurface: "exclude",
        surfaceSwitching: "include",
      } as DisplayMediaStreamOptions);
      const [sound] = this.stream.getAudioTracks();
      if (!sound) throw new Error("No sound was shared. Pick a tab, and leave its sound switched on in the browser's prompt.");
      for (const track of this.stream.getTracks()) track.addEventListener("ended", () => this.stop());
      this.context = new AudioContext();
      await this.context.audioWorklet.addModule("/voice-worklet.js");
      if (this.over) return this.release();
      const source = this.context.createMediaStreamSource(new MediaStream([sound]));
      const ears = new AudioWorkletNode(this.context, "ears", { numberOfOutputs: 0 });
      ears.port.onmessage = (e: MessageEvent<Float32Array>) => this.take(this.cutter.push(e.data));
      source.connect(ears);
      this.nodes = [source, ears];
    } catch (e) {
      this.over = true;
      this.release();
      if (e instanceof DOMException) throw new Error(e.name === "NotAllowedError" ? "Nothing was shared." : "The sound of that tab cannot be shared.");
      throw e;
    }
  }

  stop() {
    if (this.over) return;
    this.over = true;
    this.release();
    this.take(this.cutter.flush());
    this.on.ended();
  }

  private release() {
    for (const node of this.nodes) {
      if (node instanceof AudioWorkletNode) node.port.onmessage = null;
      node.disconnect();
    }
    this.nodes = [];
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
    void this.context?.close();
    this.context = null;
  }

  private take(sound: Float32Array | null) {
    if (!sound) return;
    this.waiting.push(sound);
    if (this.waiting.length > MOST_WAITING) {
      this.waiting.shift();
      this.on.problem("This computer is too busy to keep up, so a piece was left out.");
    }
    void this.send();
  }

  private async send() {
    if (this.sending) return;
    this.sending = true;
    for (let sound = this.waiting.shift(); sound; sound = this.waiting.shift()) {
      try {
        const res = await fetch(`${API_URL}/api/v1/listen?name=${encodeURIComponent(this.name)}`, {
          method: "POST",
          headers: { "Content-Type": "application/octet-stream" },
          body: toPcm(sound).buffer as ArrayBuffer,
        });
        const body = (await res.json().catch(() => null)) as { piece?: Heard | null; detail?: string } | null;
        if (!res.ok) throw new ApiError(body?.detail ?? "A piece could not be turned into text", res.status);
        if (body?.piece) this.on.heard(body.piece);
      } catch (e) {
        this.on.problem(e instanceof ApiError ? e.message : "The engine is not answering. Check that it is running.");
      }
    }
    this.sending = false;
  }
}
