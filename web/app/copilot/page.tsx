"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { ArrowUp, Check, Loader2, Plus, X } from "lucide-react";
import { Prose } from "@/components/Prose";
import { Spark } from "@/components/charts";
import { Button, ErrorNote, GradeMark, Loading } from "@/components/ui";
import { api, post, type AIStatus, type ChatMessage, type Conversation, type Report } from "@/lib/api";
import { ago, cn, pct, ratio } from "@/lib/format";
import { useApi } from "@/lib/hooks";

const IDEAS = [
  "Buy QQQ when it dips but is still above its 200-day average. Is that any good?",
  "Find me a strategy for ETFs that never fell more than 20%",
  "Hold Bitcoin only while it trends up, with a 15% trailing stop",
  "How are stocks, bonds and gold doing right now?",
];

function ReportCard({ id }: { id: string }) {
  const { data } = useApi<Report>(`/research/runs/${id}`);
  if (!data) return null;
  const step = Math.max(1, Math.floor(data.curve.length / 60));
  return (
    <Link href={`/report?id=${id}`} className="block rounded-lg border border-line-strong p-4 hover:bg-panel">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <p className="truncate font-semibold">{data.spec.name}</p>
          <GradeMark grade={data.verdict.grade} className="text-[13.5px]" />
        </div>
        <Spark values={data.curve.filter((_, i) => i % step === 0).map((p) => p.strategy)} className="h-10 w-32 shrink-0" />
      </div>
      <p className="mt-2 text-[13.5px] text-soft">
        Sharpe {ratio(data.strategy.sharpe)} against {ratio(data.benchmark.sharpe)} for {data.spec.benchmark}, {pct(data.strategy.cagr)} a year, worst fall{" "}
        {pct(data.strategy.max_drawdown, 0)}. {data.checks.filter((c) => c.passed).length} of {data.checks.length} checks passed.
      </p>
      <p className="mt-1 text-[13.5px] font-medium">Open the full report</p>
    </Link>
  );
}

function Message({ m }: { m: ChatMessage }) {
  if (m.role === "user") return <p className="ml-auto w-fit max-w-[80%] rounded-lg bg-raised px-4 py-2.5 whitespace-pre-wrap">{m.text}</p>;
  return (
    <div className="max-w-[68ch] space-y-3">
      {m.steps.map((s, i) => (
        <p key={i} className="flex items-center gap-2 text-[13.5px] text-muted">
          {s.status === "running" ? <Loader2 className="size-3.5 animate-spin" aria-hidden /> : s.status === "done" ? <Check className="size-3.5 text-up" aria-hidden /> : <X className="size-3.5 text-down" aria-hidden />}
          <span className="text-soft">{s.label}</span>
          {s.detail && <span className="truncate">{s.detail}</span>}
        </p>
      ))}
      {m.status === "working" && !m.steps.length && <p className="working text-muted">Thinking</p>}
      {m.text && (
        <div className={m.status === "failed" ? "text-down" : "text-soft"}>
          <Prose text={m.text} />
        </div>
      )}
      {m.unverified.length > 0 && (
        <p className="border-l-2 border-warn pl-3 text-[13.5px] text-warn">
          {m.unverified.join(", ")} {m.unverified.length > 1 ? "do" : "does"} not appear in any test result. Do not rely on {m.unverified.length > 1 ? "them" : "it"}.
        </p>
      )}
      {m.run_ids.map((id) => (
        <ReportCard key={id} id={id} />
      ))}
      {m.search_ids.map((id) => (
        <Link key={id} href={`/search?id=${id}`} className="block text-[13.5px] font-medium hover:underline">
          See every idea it tried
        </Link>
      ))}
    </div>
  );
}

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
  return (
    <div className="flex h-full">
      <aside className="hidden w-60 shrink-0 flex-col border-r border-line p-3 xl:flex">
        <Button className="mb-3 w-full" onClick={() => router.push("/copilot")}>
          <Plus className="size-4" aria-hidden /> New conversation
        </Button>
        <ul className="min-h-0 flex-1 space-y-0.5 overflow-y-auto">
          {home.data?.conversations.map((c) => (
            <li key={c.id}>
              <Link href={`/copilot?id=${c.id}`} className={cn("block rounded-md px-3 py-1.5", c.id === id ? "bg-raised" : "text-soft hover:text-ink")}>
                <span className="block truncate">{c.title}</span>
                <span className="text-[12.5px] text-muted">{ago(c.updated_at)}</span>
              </Link>
            </li>
          ))}
        </ul>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="min-h-0 flex-1 overflow-y-auto">
          <div className="mx-auto max-w-3xl space-y-8 px-6 py-8">
            {!convo ? (
              <div className="pt-[12vh]">
                <h1 className="type-wide text-2xl font-semibold">Describe an idea. It gets tested.</h1>
                <p className="mt-2 max-w-[60ch] text-soft">
                  The copilot turns plain words into exact rules, runs them on real history and tells you where they break. It can do
                  research only. It cannot place orders or move money.
                </p>
                <ul className="mt-6 border-t border-line">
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
            <p className="mt-2 text-[13px] text-muted">
              {builtin ? "No AI model is connected, so this is the simpler built-in assistant. " : `Using ${ai.active.model}. `}
              <Link href="/settings" className="underline underline-offset-2 hover:text-ink">
                {builtin ? "Connect a model" : "Change"}
              </Link>
            </p>
          )}
        </form>
      </div>
    </div>
  );
}

export default function CopilotPage() {
  return (
    <Suspense fallback={<Loading />}>
      <Inner />
    </Suspense>
  );
}
