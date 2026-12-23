import { API_URL, ApiError } from "@/lib/api";
import { toPcm } from "@/lib/voice/detect";
import type { Parts } from "@/lib/voice/session";

/** Why the microphone could not be opened, in words that say what to do. */
export function micProblem(e: unknown): string {
  const name = e instanceof DOMException ? e.name : "";
  if (name === "NotAllowedError" || name === "SecurityError")
    return "The microphone is blocked. Allow it for this app in your browser or system settings, or just type.";
  if (name === "NotFoundError" || name === "OverconstrainedError") return "No microphone was found. You can type instead.";
  if (name === "NotReadableError" || name === "AbortError") return "Another program is using the microphone. Close it and try again.";
  return "The microphone cannot be used in this window. You can type instead.";
}

/** The microphone and loudspeaker of this browser. Sound goes to the engine on this computer and nowhere else. */
export class BrowserSound {
  private context: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private nodes: AudioNode[] = [];
  private playing: AudioBufferSourceNode | null = null;
  private speech: AbortController | null = null;
  private opening = 0;

  private async sound(): Promise<AudioContext> {
    this.context ??= new AudioContext();
    if (this.context.state === "suspended") await this.context.resume();
    return this.context;
  }

  readonly open: Parts["open"] = async (onFrame) => {
    const attempt = ++this.opening;
    let stream: MediaStream | null = null;
    try {
      const context = await this.sound();
      // Noise suppression would remove the claps.
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: false, autoGainControl: true },
      });
      await context.audioWorklet.addModule("/voice-worklet.js");
      if (attempt !== this.opening) throw new DOMException("closed", "AbortError");
      const source = context.createMediaStreamSource(stream);
      const ears = new AudioWorkletNode(context, "ears", { numberOfOutputs: 0 });
      ears.port.onmessage = (e: MessageEvent<Float32Array>) => onFrame(e.data);
      source.connect(ears);
      this.stream = stream;
      this.nodes = [source, ears];
    } catch (e) {
      stream?.getTracks().forEach((t) => t.stop());
      throw new Error(micProblem(e));
    }
  };

  readonly close: Parts["close"] = () => {
    this.opening += 1;
    for (const node of this.nodes) {
      if (node instanceof AudioWorkletNode) node.port.onmessage = null;
      node.disconnect();
    }
    this.nodes = [];
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
  };

  readonly hear: Parts["hear"] = async (sound) => {
    const res = await fetch(`${API_URL}/api/v1/voice/hear`, {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: toPcm(sound).buffer as ArrayBuffer,
    });
    if (!res.ok) throw await failure(res);
    return (await res.json()) as { text: string; called: boolean; rest: string };
  };

  readonly speak: Parts["speak"] = async (parts) => {
    this.hush();
    const stop = new AbortController();
    this.speech = stop;
    const context = await this.sound();
    const make = async (text: string): Promise<AudioBuffer> => {
      const res = await fetch(`${API_URL}/api/v1/voice/say`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
        signal: stop.signal,
      });
      if (!res.ok) throw await failure(res);
      return context.decodeAudioData(await res.arrayBuffer());
    };
    let next = parts.length ? make(parts[0]) : null;
    for (let i = 0; i < parts.length && next; i++) {
      let clip: AudioBuffer;
      try {
        clip = await next;
      } catch (e) {
        if (stop.signal.aborted) return;
        throw e;
      }
      if (stop.signal.aborted) return;
      next = i + 1 < parts.length ? make(parts[i + 1]) : null;
      next?.catch(() => {}); // looked at on the next round
      await this.play(context, clip, stop.signal);
      if (stop.signal.aborted) return;
    }
  };

  private play(context: AudioContext, clip: AudioBuffer, stopped: AbortSignal): Promise<void> {
    return new Promise((done) => {
      const source = context.createBufferSource();
      source.buffer = clip;
      source.connect(context.destination);
      source.onended = () => done();
      stopped.addEventListener("abort", () => done(), { once: true });
      this.playing = source;
      source.start();
    });
  }

  readonly hush: Parts["hush"] = () => {
    this.speech?.abort();
    this.speech = null;
    try {
      this.playing?.stop();
    } catch {
      // It had already finished.
    }
    this.playing = null;
  };

  readonly beep: Parts["beep"] = () => {
    const c = this.context;
    if (!c) return;
    const tone = c.createOscillator();
    const volume = c.createGain();
    tone.frequency.value = 740;
    volume.gain.setValueAtTime(0.0001, c.currentTime);
    volume.gain.exponentialRampToValueAtTime(0.08, c.currentTime + 0.02);
    volume.gain.exponentialRampToValueAtTime(0.0001, c.currentTime + 0.16);
    tone.connect(volume).connect(c.destination);
    tone.start();
    tone.stop(c.currentTime + 0.18);
  };

  dispose() {
    this.hush();
    this.close();
    void this.context?.close();
    this.context = null;
  }
}

async function failure(res: Response): Promise<ApiError> {
  const body = (await res.json().catch(() => null)) as { detail?: string } | null;
  return new ApiError(body?.detail ?? "Voice stopped working", res.status);
}
