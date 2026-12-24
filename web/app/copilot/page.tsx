"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { Composer } from "@/components/copilot/Composer";
import { Evidence } from "@/components/copilot/Evidence";
import { Message } from "@/components/copilot/Message";
import { starters } from "@/components/copilot/starters";
import { ActionLabel, Ago, Button, Divider, ErrorNote, Loading, Page, Select } from "@/components/ui";
import { api, post, type AIStatus, type Ask, type Conversation, type Overview } from "@/lib/api";
import { cn } from "@/lib/format";
import { run as command, useCommand } from "@/lib/commands";
import { useApi } from "@/lib/hooks";
import { useLayout, useWide } from "@/lib/layout";

function Inner() {
  const params = useSearchParams();
  const router = useRouter();
  const id = params.get("id");
  const home = useApi<{ conversations: { id: string; title: string; updated_at: string }[]; ai: AIStatus }>("/copilot");
  const [convo, setConvo] = useState<Conversation | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(false);
  const [picked, setPicked] = useState("");
  const desk = useApi<Overview>(id ? null : "/overview");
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
        const body: Ask = { text: question, conversation_id: id, replace: editing };
        const next = await post<Conversation>("/copilot/ask", body);
        setConvo(next);
        setText("");
        setEditing(false);
        if (!id) router.replace(`/copilot?id=${next.id}`);
        void reloadHome();
      } catch (e) {
        setError(e instanceof Error ? e.message : "Could not send that");
      }
    },
    [id, router, reloadHome, editing],
  );

  async function stop() {
    if (!convo) return;
    try {
      setConvo(await post<Conversation>(`/copilot/${convo.id}/stop`));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not stop it");
    }
    box.current?.focus();
  }
  function edit() {
    const asked = convo?.messages.findLast((m) => m.role === "user");
    if (!asked) return;
    setText(asked.text);
    setEditing(true);
  }

  // The newest result is open beside the conversation unless another was chosen in it.
  const runs = convo?.messages.flatMap((m) => m.run_ids) ?? [];
  const run = runs.includes(picked) ? picked : (runs[runs.length - 1] ?? "");

  const ask = params.get("ask");
  const about = params.get("run");
  useEffect(() => {
    if (asked.current || id) return;
    if (ask) {
      asked.current = true;
      void send(ask);
    } else if (about) {
      asked.current = true;
      setText(`About report ${about}: what is its biggest weakness?`);
      box.current?.focus();
    }
  }, [ask, about, id, send]);

  const ai = home.data?.ai;
  const builtin = ai?.active.provider === "builtin";
  const talks = home.data?.conversations ?? [];
  const fresh = useCallback(() => {
    router.push("/copilot");
    setText("");
    setEditing(false);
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
      inspector={run && <Evidence key={run} id={run} />}
      inspectorLabel="Evidence"
      actions={
        <Button small onClick={fresh} aria-label="New conversation" title="New conversation">
          <ActionLabel verb="New" rest="conversation" />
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
                      <Ago at={c.updated_at} className="text-meta text-muted" />
                    </Link>
                  </li>
                ))}
              </ul>
            </aside>
            <Divider before label="Resize the conversation list" axis="x" size={side} min={160} max={400} onSize={setSide} onReset={() => setSide(220)} />
          </>
        )}
        <div className="flex min-w-0 flex-1 flex-col">
          {convo ? (
            <div className="min-h-0 flex-1 overflow-y-auto">
              <div className="mx-auto max-w-3xl space-y-8 px-6 py-6">
                {convo.messages.map((m) => (
                  <Message
                    key={m.id}
                    m={m}
                    run={run}
                    onRun={(next) => {
                      setPicked(next);
                      command("show-inspector");
                    }}
                  />
                ))}
                <div ref={end} />
              </div>
            </div>
          ) : id ? (
            <div className="mx-auto w-full max-w-3xl flex-1 px-6">
              <Loading label="Opening the conversation" />
            </div>
          ) : null}
          {(convo || !id) && (
            <div className={cn("mx-auto w-full max-w-3xl px-6", convo ? "pt-2 pb-4" : "my-auto")}>
              <ErrorNote>{error}</ErrorNote>
              {editing && (
                <p className="mb-1 flex gap-3 text-muted">
                  Editing the last question. Its answer will be replaced.
                  <button
                    type="button"
                    className="underline underline-offset-2 hover:text-ink"
                    onClick={() => {
                      setEditing(false);
                      setText("");
                    }}
                  >
                    Cancel
                  </button>
                </p>
              )}
              <Composer box={box} text={text} onText={setText} working={working} onSend={() => void send(text)} onStop={() => void stop()} onEdit={convo ? edit : undefined} />
              {!convo && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {starters(desk.data).map((q) => (
                    <button key={q} type="button" onClick={() => void send(q)} className="min-h-7 rounded-md border border-line-strong px-2 text-left text-soft hover:bg-raised hover:text-ink">
                      {q}
                    </button>
                  ))}
                </div>
              )}
              {ai && (
                <p className="mt-3 text-meta text-muted">
                  Research only. It cannot place orders or move money. {builtin ? "No model is connected, so built-in rules answer. " : `Using ${ai.active.model}. `}
                  <Link href="/settings?pane=models" className="underline underline-offset-2 hover:text-ink">
                    {builtin ? "Connect a model" : "Change"}
                  </Link>
                </p>
              )}
            </div>
          )}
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
