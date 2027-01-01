"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef } from "react";
import { History, Maximize2, SquarePen, X } from "lucide-react";
import { Composer } from "@/components/copilot/Composer";
import { Message } from "@/components/copilot/Message";
import { ModelBar } from "@/components/copilot/ModelBar";
import { starters } from "@/components/copilot/starters";
import { useChat } from "@/components/copilot/useChat";
import { Divider, ErrorNote, showMenu } from "@/components/ui";
import type { AIStatus, Overview } from "@/lib/api";
import { useCommand } from "@/lib/commands";
import { cn } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useLayout, useWide } from "@/lib/layout";

export const BOT = "Skaithbot";
const WIDTH = { size: 340, min: 290, max: 620 };
const tool = "flex size-7 shrink-0 items-center justify-center rounded text-muted hover:bg-raised hover:text-ink";

/** Skaithbot beside whatever is on screen. It keeps its conversation while you move between screens. */
export function BotSidebar({ overview, onClose }: { overview: Overview | null; onClose: () => void }) {
  const router = useRouter();
  const roomy = useWide(1000);
  const [width, setWidth] = useLayout<number>("bot.width", WIDTH.size);
  const [id, setId] = useLayout<string>("bot.conversation", "");
  const home = useApi<{ conversations: { id: string; title: string }[]; ai: AIStatus }>("/copilot");
  const reloadHome = home.reload;
  const chat = useChat(id || null, (next) => {
    setId(next);
    void reloadHome();
  });
  const box = useRef<HTMLTextAreaElement | null>(null);
  const end = useRef<HTMLDivElement | null>(null);
  const { convo, last, working, error, clear } = chat;
  const lost = !!error && !convo && !!id;

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [convo?.messages.length, last?.steps.length, last?.status]);
  // A conversation that was deleted elsewhere is no reason to be stuck.
  useEffect(() => {
    if (lost) setId("");
  }, [lost, setId]);

  const fresh = () => {
    setId("");
    clear();
    box.current?.focus();
  };
  useCommand("focus-bot", () => box.current?.focus());

  const ai = home.data?.ai;
  const pair = ai?.preference.partner;
  const talks = home.data?.conversations ?? [];
  return (
    <>
      {roomy && <Divider label={`Resize ${BOT}`} axis="x" size={width} min={WIDTH.min} max={WIDTH.max} onSize={setWidth} onReset={() => setWidth(WIDTH.size)} />}
      <aside
        aria-label={BOT}
        style={{ width: roomy ? `min(${width}px, 42%)` : `min(${WIDTH.size}px, 100%)` }}
        className={cn("flex shrink-0 flex-col bg-ground print:hidden", !roomy && "absolute inset-y-0 right-0 z-30 border-l border-line-strong shadow-[0_8px_24px_rgb(0_0_0/0.45)]")}
      >
        <div className="flex h-10 shrink-0 items-center gap-0.5 border-b border-line pr-2 pl-4">
          <h2 className="mr-auto font-medium">{BOT}</h2>
          <button type="button" aria-label="New conversation" title="New conversation" onClick={fresh} className={tool}>
            <SquarePen className="size-4" aria-hidden />
          </button>
          {talks.length > 0 && (
            <button
              type="button"
              aria-label="Earlier conversations"
              title="Earlier conversations"
              onClick={(e) => showMenu(e, "Earlier conversations", talks.slice(0, 12).map((t) => ({ label: t.title.length > 46 ? `${t.title.slice(0, 44)}…` : t.title, checked: t.id === id, onSelect: () => setId(t.id) })))}
              className={tool}
            >
              <History className="size-4" aria-hidden />
            </button>
          )}
          <button type="button" aria-label="Open on its own page" title="Open on its own page" onClick={() => router.push(id ? `/copilot?id=${id}` : "/copilot")} className={tool}>
            <Maximize2 className="size-4" aria-hidden />
          </button>
          <button type="button" aria-label={`Close ${BOT}`} title="Close" onClick={onClose} className={tool}>
            <X className="size-4" aria-hidden />
          </button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4">
          {convo ? (
            <div className="space-y-6">
              {convo.messages.map((m) => (
                <Message key={m.id} m={m} run="" onRun={(run) => router.push(`/report?id=${run}`)} />
              ))}
              <div ref={end} />
            </div>
          ) : (
            <ul className="space-y-2">
              {starters(overview).map((q) => (
                <li key={q}>
                  <button type="button" onClick={() => void chat.send(q)} className="w-full rounded-md border border-line-strong px-3 py-1.5 text-left text-soft hover:bg-raised hover:text-ink">
                    {q}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="shrink-0 px-3 pb-3">
          {error && !lost && (
            <div className="mb-2">
              <ErrorNote>{error}</ErrorNote>
            </div>
          )}
          <Composer
            box={box}
            text={chat.text}
            onText={chat.setText}
            working={working}
            onSend={() => void chat.send(chat.text)}
            onStop={() => void chat.stop()}
            onEdit={convo ? chat.edit : undefined}
            models={ai && <ModelBar ai={ai} onChange={() => void reloadHome()} />}
          />
          <p className="mt-2 px-1 text-meta text-muted">{pair ? "Both models answer, then the first one checks and merges them. Takes about twice as long." : "Tests ideas and answers questions. It cannot place orders."}</p>
        </div>
      </aside>
    </>
  );
}
