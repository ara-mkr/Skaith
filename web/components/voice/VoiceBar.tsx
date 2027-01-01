"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Mic, MicOff, Square } from "lucide-react";
import { Button, Dialog, ErrorNote } from "@/components/ui";
import { post, type VoiceState } from "@/lib/api";
import { cn } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { BrowserSound } from "@/lib/voice/browser";
import { VoiceSession, type VoiceView } from "@/lib/voice/session";

const REST: VoiceView = { mode: "off", live: false, always: false, heard: "", problem: "" };
const megabytes = (bytes: number) => `${Math.round(bytes / 1e6)} MB`;

/** Offers the one-time download. The coach, podcasts and listening to a tab all use the same files. */
export function VoiceSetup({ state, onClose, reload }: { state: VoiceState; onClose: () => void; reload: () => Promise<void> }) {
  const [error, setError] = useState("");
  const busy = state.status === "downloading";
  return (
    <Dialog title="Set up voice" onClose={onClose}>
      <div className="space-y-3 text-soft">
        <p>
          Voice needs a one-time download of {megabytes(state.total)} from Hugging Face and GitHub: one British voice, and the part that turns your words into
          text.
        </p>
        <p>
          After that everything runs on this computer. What the microphone hears is turned into text here, is never saved, and is never sent anywhere. The text
          of your question goes to the same AI as when you type it.
        </p>
      </div>
      {busy && (
        <div className="mt-5" role="status">
          <p className="mb-1.5 text-body">
            {megabytes(state.done)} of {megabytes(state.total)}
          </p>
          <div className="h-1 overflow-hidden rounded-full bg-line">
            <div className="h-full bg-strategy transition-[width]" style={{ width: `${(100 * state.done) / state.total}%` }} />
          </div>
        </div>
      )}
      <div className="mt-3">
        <ErrorNote>{error || state.error}</ErrorNote>
      </div>
      <div className="mt-5 flex justify-end gap-2">
        <Button look="quiet" onClick={onClose}>
          {busy ? "Close, keep downloading" : "Not now"}
        </Button>
        {!busy && (
          <Button
            look="primary"
            onClick={async () => {
              try {
                await post("/voice/download");
                await reload();
              } catch (e) {
                setError(e instanceof Error ? e.message : "The download did not start");
              }
            }}
          >
            Download {megabytes(state.total)}
          </Button>
        )}
      </div>
    </Dialog>
  );
}

/** Talk to the coach. `ask` sends the words and resolves with what the coach says. */
export function VoiceBar({ name, ask }: { name: string; ask: (text: string) => Promise<string> }) {
  const [view, setView] = useState<VoiceView>(REST);
  const [setup, setSetup] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const state = useApi<VoiceState>("/voice", downloading ? 1_000 : 0);
  const asking = useRef(ask);
  asking.current = ask;
  const session = useRef<VoiceSession | null>(null);
  const status = state.data?.status;

  useEffect(() => setDownloading(status === "downloading"), [status]);
  useEffect(() => {
    if (status === "ready") setSetup(false);
  }, [status]);

  useEffect(() => {
    const sound = new BrowserSound();
    const made = new VoiceSession({ ...sound, ask: (text) => asking.current(text) }, setView);
    session.current = made;
    return () => {
      made.shutDown();
      sound.dispose();
      session.current = null;
    };
  }, []);

  const ready = status === "ready" && !!state.data?.possible;
  const start = useCallback(
    (how: "press" | "always", on = true) => {
      if (!ready) return setSetup(true);
      void post("/voice/warm").catch(() => {});
      if (how === "press") void session.current?.press();
      else void session.current?.setAlways(on);
    },
    [ready],
  );

  const mode = view.mode;
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "j") {
        e.preventDefault();
        start("press");
      } else if (e.key === "Escape" && mode !== "off" && mode !== "waiting") session.current?.stop();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [start, mode]);

  if (!state.data) return null;
  if (!state.data.possible) return <p className="text-meta text-muted">Voice works in the desktop app, on the computer that runs it.</p>;

  const busy = mode !== "off" && mode !== "waiting";
  const words = {
    off: "",
    waiting: `Say "Hey ${name}" or clap twice`,
    listening: "Listening",
    understanding: "Working out what you said",
    thinking: `${name} is thinking`,
    speaking: `${name} is talking. Speak up to interrupt`,
  }[mode];

  return (
    <div className="space-y-1.5">
      <div className="flex items-center gap-2">
        <Button small look={busy ? "primary" : "plain"} onClick={() => start("press")} title="Ctrl or ⌘ and J" aria-keyshortcuts="Control+J Meta+J">
          {busy ? <Square className="size-3.5" aria-hidden /> : <Mic className="size-4" aria-hidden />}
          {busy ? "Stop" : "Talk"}
        </Button>
        {view.live ? (
          <button
            type="button"
            onClick={() => session.current?.shutDown()}
            title="Turn the microphone off"
            className="flex h-7 items-center gap-2 rounded-md border border-down/60 px-2.5 text-body font-medium text-down hover:bg-down/10"
          >
            <span aria-hidden className={cn("size-2 rounded-full bg-down", mode === "listening" && "working")} />
            Microphone on
            <MicOff className="size-4" aria-hidden />
            <span className="sr-only">. Turn it off</span>
          </button>
        ) : (
          <label className="flex items-center gap-2 text-body text-soft">
            <input type="checkbox" className="size-4 accent-(--ink)" checked={view.always} onChange={(e) => start("always", e.target.checked)} />
            Listen for &quot;Hey {name}&quot;
          </label>
        )}
      </div>
      <p role="status" className="min-h-5 text-body text-muted">
        {view.problem ? <span className="text-warn">{view.problem}</span> : words}
        {view.heard && mode !== "off" && mode !== "waiting" && <span className="text-soft"> &ldquo;{view.heard}&rdquo;</span>}
      </p>
      {setup && !ready && <VoiceSetup state={state.data} onClose={() => setSetup(false)} reload={state.reload} />}
    </div>
  );
}
