"use client";

import Link from "next/link";
import type { AiSpace } from "@/lib/api";
import { cn, moment, veiled } from "@/lib/format";
import { TRIGGERS } from "./labels";

interface Entry {
  at: string;
  text: string;
  cls: string;
  /** Where the evidence is. */
  report?: string;
  round?: string;
}

/** Everything it did, newest first, with the evidence beside it. */
function entries(s: AiSpace): Entry[] {
  const known = [...s.sleeves];
  const events = s.events.map((e) => ({
    at: e.at,
    text: veiled(e.text),
    cls: e.kind === "end" ? "text-down" : e.kind === "warning" ? "text-warn" : "text-ink",
    report: known.find((v) => e.text.includes(v.name))?.run_id,
  }));
  const rounds = s.cycles.map((c) => {
    const tested = c.ideas.filter((i) => i.status === "tested").length;
    return {
      at: c.at,
      text: `${TRIGGERS[c.trigger]}: tested ${tested} ${tested === 1 ? "idea" : "ideas"}, ${c.chosen.length ? `kept ${c.chosen.length}` : "kept none"}`,
      cls: "text-ink",
      round: c.id,
    };
  });
  return [...events, ...rounds].sort((a, b) => b.at.localeCompare(a.at));
}

export function Timeline({ s, onRound }: { s: AiSpace; onRound: (id: string) => void }) {
  return (
    <ol>
      {entries(s).map((e, i) => (
        <li key={i} className="flex min-h-8 items-center gap-4 border-b border-line px-6 py-1 last:border-0">
          <time dateTime={e.at} className="w-24 shrink-0 text-muted">
            {moment(e.at)}
          </time>
          <span className={cn("min-w-0 flex-1", e.cls)}>{e.text}</span>
          {e.round ? (
            <button type="button" onClick={() => onRound(e.round ?? "")} className="shrink-0 text-soft underline underline-offset-2 hover:text-ink">
              Open round
            </button>
          ) : (
            e.report && (
              <Link href={`/report?id=${e.report}`} className="shrink-0 text-soft underline underline-offset-2 hover:text-ink">
                Open report
              </Link>
            )
          )}
        </li>
      ))}
    </ol>
  );
}
