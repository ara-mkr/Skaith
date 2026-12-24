"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import Link from "next/link";
import { ArrowUp, Loader2 } from "lucide-react";
import { Button, ErrorNote } from "@/components/ui";
import type { CoachMessage, CoachState } from "@/lib/api";
import { cn } from "@/lib/format";

const IDEAS = ["Draw the important levels", "Show the risk of my order", "How are my trades going?"];

function Line({ m, onUse }: { m: CoachMessage; onUse: (m: CoachMessage) => void }) {
  if (m.role === "user") return <p className="ml-auto w-fit max-w-[85%] rounded-lg bg-raised px-3 py-2 whitespace-pre-wrap">{m.text}</p>;
  if (m.status === "working")
    return (
      <p className="flex items-center gap-2 text-muted" role="status">
        <Loader2 className="size-3.5 animate-spin" aria-hidden /> Thinking
      </p>
    );
  return (
    <div className="space-y-1.5">
      <p className={cn("whitespace-pre-wrap", m.status === "failed" ? "text-down" : "text-soft")}>{m.text}</p>
      {m.drawings.length > 0 && (
        <p className="text-body text-muted">
          {m.drawings.length === 1 ? "One new drawing" : `${m.drawings.length} new drawings`} on {m.symbol}, explained under Drawings.
        </p>
      )}
      {m.ticket && (
        <Button small onClick={() => onUse(m)}>
          Put this in the ticket again
        </Button>
      )}
      {m.note && <p className="text-meta text-muted">{m.note}</p>}
    </div>
  );
}

export function CoachPanel({
  state,
  error,
  onAsk,
  onUse,
  voice,
}: {
  state: CoachState | null;
  error: string;
  onAsk: (text: string) => void;
  onUse: (m: CoachMessage) => void;
  voice?: ReactNode;
}) {
  const [text, setText] = useState("");
  const log = useRef<HTMLDivElement | null>(null);
  const end = useRef<HTMLDivElement | null>(null);
  const seen = useRef<string | null>(null);
  const loaded = state !== null;
  const messages = state?.messages ?? [];
  const last = messages[messages.length - 1];
  const working = last?.status === "working";
  const name = state?.name ?? "Coach";
  useEffect(() => {
    if (!loaded) return;
    const now = `${messages.length} ${last?.status}`;
    if (messages.length && log.current) log.current.scrollTop = log.current.scrollHeight;
    // Move the page only for a reply that arrives later. On load it would hide the chart.
    if (seen.current !== null && seen.current !== now) end.current?.scrollIntoView({ block: "nearest" });
    seen.current = now;
  }, [loaded, messages.length, last?.status]);

  return (
    <section aria-label={`${name}, your coach`} className="flex min-h-64 flex-1 flex-col border-t border-line lg:min-h-0">
      <div ref={log} className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4" aria-live="polite">
        {messages.length === 0 && (
          <div>
            <p className="font-semibold">{name}, trading coach</p>
            <p className="mt-1 text-body text-soft">
              Ask about an order, a warning or your habits, or have it draw on the chart. It can fill in the ticket, but only you can send an order.
            </p>
            <ul className="mt-3 space-y-1">
              {IDEAS.map((q) => (
                <li key={q}>
                  <button type="button" onClick={() => onAsk(q)} className="text-left text-body text-muted underline underline-offset-2 hover:text-ink">
                    {q}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        {messages.map((m) => (
          <Line key={m.id} m={m} onUse={onUse} />
        ))}
        <div ref={end} />
      </div>
      <div className="space-y-2 px-4 pb-3">
        <ErrorNote>{error}</ErrorNote>
        {voice}
        <form
          className="flex items-center gap-2 rounded-lg border border-line-strong bg-panel p-1.5 focus-within:border-ink"
          onSubmit={(e) => {
            e.preventDefault();
            if (!text.trim() || working) return;
            onAsk(text.trim());
            setText("");
          }}
        >
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={`Ask ${name}`}
            aria-label={`Ask ${name}`}
            style={{ outline: "none" }}
            className="h-7 min-w-0 flex-1 bg-transparent px-2 placeholder:text-muted focus:outline-none"
          />
          <button type="submit" aria-label="Send" title={working ? "Wait for the answer first" : text.trim() ? "Send  ↩" : "Type a question first"} disabled={working || !text.trim()} className="flex size-7 shrink-0 items-center justify-center rounded-md bg-ink text-ground hover:bg-white disabled:bg-line-strong disabled:text-muted">
            <ArrowUp className="size-4" />
          </button>
        </form>
        <p className="text-meta text-muted">
          {state && !state.has_ai ? (
            <>
              No AI is connected, so fixed rules answer.{" "}
              <Link href="/settings" className="underline underline-offset-2 hover:text-ink">
                Connect one
              </Link>
            </>
          ) : (
            "For practice. Not financial advice."
          )}
        </p>
      </div>
    </section>
  );
}
