"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useToast } from "@/components/ToastProvider";
import { Button, Dialog, ErrorNote, Field, Loading, Page, inputClass } from "@/components/ui";
import { VoiceSetup } from "@/components/voice/VoiceBar";
import { del, type VoiceState } from "@/lib/api";
import { moment } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { TabSound, canShareSound, type Heard } from "@/lib/voice/tab";

interface View {
  pieces: Heard[];
}

export default function ListenPage() {
  const toast = useToast();
  const { data, error, reload } = useApi<View>("/listen");
  const [downloading, setDownloading] = useState(false);
  const voice = useApi<VoiceState>("/voice", downloading ? 1_000 : 0);
  const [able, setAble] = useState<boolean | null>(null);
  const [name, setName] = useState("");
  const [on, setOn] = useState(false);
  const [problem, setProblem] = useState("");
  const [setup, setSetup] = useState(false);
  const [clearing, setClearing] = useState(false);
  const [fresh, setFresh] = useState<Heard[]>([]);
  const tab = useRef<TabSound | null>(null);

  useEffect(() => setAble(canShareSound()), []);
  useEffect(() => () => tab.current?.stop(), []);
  const status = voice.data?.status;
  useEffect(() => {
    setDownloading(status === "downloading");
    if (status === "ready") setSetup(false);
  }, [status]);

  const listen = useCallback(async () => {
    setProblem("");
    if (status !== "ready") return setSetup(true);
    const made = new TabSound(name.trim(), {
      heard: (piece) => setFresh((all) => [piece, ...all]),
      ended: () => setOn(false),
      problem: setProblem,
    });
    tab.current = made;
    try {
      await made.start();
      setOn(true);
    } catch (e) {
      setProblem(e instanceof Error ? e.message : "The sound could not be shared.");
    }
  }, [name, status]);

  const clear = async () => {
    try {
      await del("/listen");
      setFresh([]);
      await reload();
      toast("good", "Text deleted");
    } catch (e) {
      toast("bad", "Not deleted", e instanceof Error ? e.message : undefined);
    }
    setClearing(false);
  };

  if (!data || able === null) return <Page title="Listen">{error ? <ErrorNote retry={reload}>{error}</ErrorNote> : <Loading />}</Page>;
  const known = new Set(data.pieces.map((p) => p.id));
  const pieces = [...fresh.filter((p) => !known.has(p.id)), ...data.pieces];
  return (
    <Page
      title="Listen"
      back={{ href: "/watcher", label: "Watcher" }}
      flush
      help="Turns the talk in a browser tab into text on this computer, for the watcher to read. You pick the tab in your browser's own prompt. The sound is never saved or sent anywhere. The text stays here for 14 days, and the parts about markets go to your AI model with the other news."
      actions={
        pieces.length > 0 && (
          <Button small look="quiet" onClick={() => setClearing(true)}>
            Delete text…
          </Button>
        )
      }
    >
      <div className="border-b border-line px-4 pt-4 pb-2">
        {able ? (
          <form
            className="flex max-w-[640px] items-end gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (on) tab.current?.stop();
              else void listen();
            }}
          >
            <div className="min-w-0 flex-1">
              <Field label="What are you watching?">
                <input className={inputClass} maxLength={80} placeholder="Name of the stream or show" value={name} disabled={on} onChange={(e) => setName(e.target.value)} />
              </Field>
            </div>
            <Button type="submit" look={on ? "plain" : "primary"}>
              {on ? "Stop listening" : "Listen to a tab…"}
            </Button>
          </form>
        ) : (
          <div className="flex max-w-[640px] flex-wrap items-center justify-between gap-3">
            <p className="text-soft">This window cannot hear a browser tab. Open this page in Chrome or Edge on this computer.</p>
            <Button small onClick={() => void navigator.clipboard.writeText(location.href).then(() => toast("good", "Address copied"))}>
              Copy address
            </Button>
          </div>
        )}
        <p role="status" className="mt-2 min-h-5 text-muted">
          {problem ? <span className="text-warn">{problem}</span> : on ? "Listening. Text appears about every 20 seconds. Keep this page open." : ""}
        </p>
      </div>
      {pieces.length ? (
        <ul>
          {pieces.map((p) => (
            <li key={p.id} className="flex items-baseline gap-4 border-b border-line px-4 py-2">
              <span className="w-24 shrink-0 text-meta text-muted">{moment(p.heard_at)}</span>
              <span className="w-36 shrink-0 truncate text-soft" title={p.show}>
                {p.show}
              </span>
              <span className="min-w-0 flex-1 select-text">{p.text}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="px-4 py-3 text-muted">Nothing heard yet.</p>
      )}
      {setup && voice.data && <VoiceSetup state={voice.data} onClose={() => setSetup(false)} reload={voice.reload} />}
      {clearing && (
        <Dialog title="Delete the text of every tab?" onClose={() => setClearing(false)}>
          <p className="text-soft">Headlines the watcher has already read stay in its list.</p>
          <div className="mt-6 flex justify-end gap-2">
            <Button look="quiet" onClick={() => setClearing(false)}>
              Cancel
            </Button>
            <Button look="destroy" onClick={() => void clear()}>
              Delete text
            </Button>
          </div>
        </Dialog>
      )}
    </Page>
  );
}
