"use client";

import Link from "next/link";
import { Check, Loader2, X } from "lucide-react";
import { ModelLogo } from "@/components/ModelLogo";
import { Prose } from "@/components/Prose";
import { type ChatMessage } from "@/lib/api";
import { logoOf } from "@/lib/models";
import { ReportCard } from "./ReportCard";

export function Message({ m, run, onRun }: { m: ChatMessage; run: string; onRun: (id: string) => void }) {
  if (m.role === "user") return <p className="ml-auto w-fit max-w-[80%] rounded-lg bg-raised px-4 py-2.5 whitespace-pre-wrap">{m.text}</p>;
  return (
    <div className="max-w-[68ch] space-y-3">
      {m.steps.map((s, i) => (
        <p key={i} className="flex items-center gap-2 text-body text-muted">
          {s.status === "running" ? <Loader2 className="size-3.5 animate-spin" aria-hidden /> : s.status === "done" ? <Check className="size-3.5 text-up" aria-hidden /> : <X className="size-3.5 text-down" aria-hidden />}
          <span className="text-soft">{s.label}</span>
          {s.detail && <span className="truncate">{s.detail}</span>}
        </p>
      ))}
      {m.status === "working" && !m.steps.length && <p className="text-muted">Starting</p>}
      {m.text && (
        <div className={m.status === "failed" ? "text-down" : "text-soft"}>
          <Prose text={m.text} />
        </div>
      )}
      {m.status !== "working" && m.model && (
        <p className="flex flex-wrap items-center gap-x-1.5 text-meta text-muted">
          {m.model.split(" + ").map((name, i) => (
            <span key={name} className="inline-flex items-center gap-1.5">
              {i > 0 && "+"}
              <ModelLogo of={logoOf(m.provider, name)} className="size-3" />
              {name.replace(" (your plan)", "").replace(/^ChatGPT (?=gpt)|^Claude (?=claude)|^Grok (?=grok)|^Muse (?=muse)/, "")}
            </span>
          ))}
        </p>
      )}
      {m.unverified.length > 0 && (
        <p className="dot text-body text-warn [--dot:var(--warn)]">
          {m.unverified.join(", ")} {m.unverified.length > 1 ? "do" : "does"} not appear in any test result. Do not rely on {m.unverified.length > 1 ? "them" : "it"}.
        </p>
      )}
      {m.run_ids.map((id) => (
        <ReportCard key={id} id={id} open={run === id} onOpen={() => onRun(id)} />
      ))}
      {m.search_ids.map((id) => (
        <Link key={id} href={`/search?id=${id}`} className="block text-body font-medium hover:underline">
          Open the search
        </Link>
      ))}
    </div>
  );
}
