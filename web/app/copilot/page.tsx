"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { ArrowUp } from "lucide-react";
import { Button, Divider, ErrorNote, Loading, Page, Select } from "@/components/ui";
import { api, post, type AIStatus, type Conversation } from "@/lib/api";
import { ago, cn } from "@/lib/format";
import { useCommand } from "@/lib/commands";
import { useApi } from "@/lib/hooks";
import { useLayout, useWide } from "@/lib/layout";
import { IDEAS } from "@/components/copilot/ideas";
import { Message } from "@/components/copilot/Message";

function Inner() {
  const params = useSearchParams();
  const router = useRouter();
  const id = params.get("id");
  const home = useApi<{ conversations: { id: string; title: string; updated_at: string }[]; ai: AIStatus }>("/copilot");
  const [convo, setConvo] = useState<Conversation | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const end = useRef<HTMLDivElement | null>(null);
  const box = useRef<HTMLTextAreaElement | null>(null);
  const roomy = useWide(1100);
  const [side, setSide] = useLayout<number>("copilot.width", 220);
  const asked = useRef(false);
  const last = convo?.messages[convo.messages.length - 1];
  const working = last?.status === "working";
  const reloadHome = home.reload;

  useEffect(() => {
    if (!id) return setConvo(null);
    let live = true;
    api<Conversation>(`/copilot/${id}`)
      .then((c) => live && setConvo(c))
      .catch((e: Error) => live && setError(e.message));
    return () => {
      live = false;
    };
  }, [id]);

  useEffect(() => {
    if (!working || !convo) return;
    const timer = setInterval(() => {
      api<Conversation>(`/copilot/${convo.id}`)
        .then(setConvo)
        .catch(() => {});
    }, 500);
    return () => clearInterval(timer);
  }, [working, convo]);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [convo?.messages.length, last?.steps.length, last?.status]);

  const send = useCallback(
    async (question: string) => {
      if (!question.trim()) return;
      setError("");
      try {
        const next = await post<Conversation>("/copilot/ask", { text: question, conversation_id: id });
        setConvo(next);
        setText("");
        if (!id) router.replace(`/copilot?id=${next.id}`);
        void reloadHome();
      } catch (e) {
        setError(e instanceof Error ? e.message : "Could not send that");
      }
    },
    [id, router, reloadHome],
  );

  const ask = params.get("ask");
  const run = params.get("run");
  useEffect(() => {
    if (asked.current || id) return;
    if (ask) {
      asked.current = true;
      void send(ask);
    } else if (run) {
      asked.current = true;
      setText(`About report ${run}: what is its biggest weakness?`);
      box.current?.focus();
    }
  }, [ask, run, id, send]);

  const ai = home.data?.ai;
  const builtin = ai?.active.provider === "builtin";
  const talks = home.data?.conversations ?? [];
  const fresh = useCallback(() => {
    router.push("/copilot");
    box.current?.focus();
  }, [router]);
  useCommand("new-conversation", fresh);

  return (
    <Page
      title="Copilot"
      flush
      help="The copilot turns plain words into exact rules, runs them on real history and tells you where they break. It can do research only. It cannot place orders or move money."
      views={
        !roomy &&
        talks.length > 0 && (
          <Select
            label="Conversation"
            className="h-7 w-56"
            value={id ?? ""}
            onChange={(next) => router.push(next ? `/copilot?id=${next}` : "/copilot")}
            options={[{ id: "", label: "New conversation" }, ...talks.map((c) => ({ id: c.id, label: c.title }))]}
          />
        )
      }
      actions={
        <Button small onClick={fresh}>
          New conversation
        </Button>
      }
    >
      <div className="flex h-full">
        {roomy && talks.length > 0 && (
          <>
            <aside aria-label="Conversations" className="shrink-0 overflow-y-auto p-2" style={{ width: side }}>
              <ul>
                {talks.map((c) => (
                  <li key={c.id}>
                    <Link href={`/copilot?id=${c.id}`} data-row title={c.title} aria-current={c.id === id ? "page" : undefined} className={cn("block cursor-default rounded-md px-2 py-1", c.id === id ? "bg-raised" : "text-soft hover:bg-panel hover:text-ink")}>
                      <span className="block truncate">{c.title}</span>
                      <span className="text-meta text-muted">{ago(c.updated_at)}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </aside>
            <Divider before label="Resize the conversation list" axis="x" size={side} min={160} max={400} onSize={setSide} onReset={() => setSide(220)} />
          </>
        )}
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="min-h-0 flex-1 overflow-y-auto">
          <div className="mx-auto max-w-3xl space-y-8 px-6 py-8">
            {!convo ? (
              <div>
                <h2 className="text-muted">Things to ask</h2>
                <ul className="mt-2 border-t border-line">
                  {IDEAS.map((q) => (
                    <li key={q} className="border-b border-line">
                      <button type="button" onClick={() => void send(q)} className="w-full py-3 text-left text-soft hover:text-ink">
                        {q}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              convo.messages.map((m) => <Message key={m.id} m={m} />)
            )}
            <div ref={end} />
          </div>
        </div>
        <form
          className="mx-auto w-full max-w-3xl px-6 pb-5"
          onSubmit={(e) => {
            e.preventDefault();
            void send(text);
          }}
        >
          <ErrorNote>{error}</ErrorNote>
          <div className="mt-2 flex items-end gap-2 rounded-lg border border-line-strong bg-panel p-2 focus-within:border-ink">
            <textarea
              ref={box}
              value={text}
              rows={Math.min(6, Math.max(1, text.split("\n").length))}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  if (!working) void send(text);
                }
              }}
              placeholder="Describe a strategy, or ask about one"
              aria-label="Message"
              className="min-h-8 flex-1 resize-none bg-transparent px-2 py-1.5 placeholder:text-muted focus:outline-none"
            />
            <button
              type="submit"
              aria-label="Send"
              disabled={working || !text.trim()}
              className="flex size-9 shrink-0 items-center justify-center rounded-md bg-ink text-ground transition-colors hover:bg-white disabled:bg-line-strong disabled:text-muted"
            >
              <ArrowUp className="size-5" />
            </button>
          </div>
          {ai && (
            <p className="mt-2 text-body text-muted">
              Research only: it cannot place orders or move money. {builtin ? "No AI model is connected, so this is the simpler built-in assistant. " : `Using ${ai.active.model}. `}
              <Link href="/settings" className="underline underline-offset-2 hover:text-ink">
                {builtin ? "Connect a model" : "Change"}
              </Link>
            </p>
          )}
        </form>
      </div>
      </div>
    </Page>
  );
}

export default function CopilotPage() {
  return (
    <Suspense fallback={<Loading />}>
      <Inner />
    </Suspense>
  );
}
