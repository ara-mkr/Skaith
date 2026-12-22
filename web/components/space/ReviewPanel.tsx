"use client";

import Link from "next/link";
import { Button, buttonClass } from "@/components/ui";
import { type SpaceDetail } from "@/lib/api";
import { moment } from "@/lib/format";

export function ReviewPanel({ space, onRestart, onReview }: { space: SpaceDetail; onRestart: (override: boolean) => void; onReview: () => void }) {
  const r = space.review;
  if (!r)
    return (
      <div className="rounded-lg border border-down/50 p-5">
        <p className="type-wide font-semibold">Stopped itself. {space.status_reason}</p>
        <p className="working mt-1 text-soft">Working out what went wrong and testing possible fixes.</p>
        <Button small look="quiet" className="mt-3" onClick={onReview}>
          Run the review again
        </Button>
      </div>
    );
  const waiting = r.restart_after && Date.parse(r.restart_after) > Date.now();
  return (
    <div className="rounded-lg border border-line-strong bg-panel p-6">
      <p className="text-soft">Stopped itself. {space.status_reason}</p>
      <h2 className="type-wide mt-1 text-lg font-semibold">{r.headline}</h2>
      <p className="mt-1 max-w-[70ch] text-soft">{r.explanation}</p>
      <div className="mt-5 grid gap-8 md:grid-cols-2">
        <div>
          <h3 className="mb-2 font-semibold">What caused it</h3>
          <ul className="space-y-2">
            {r.causes.map((c) => (
              <li key={c.title}>
                {c.title}. <span className="text-soft">{c.detail}</span>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h3 className="mb-2 font-semibold">Mistakes and lesson</h3>
          <ul className="list-disc space-y-1 pl-4 text-soft">
            {r.mistakes.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
          <p className="mt-3 border-l-2 border-brand pl-3">{r.lesson}</p>
          <p className="mt-2 text-[13px] text-muted">Figures come from recorded trades. Written by {r.written_by}.</p>
        </div>
      </div>
      <div className="mt-6 flex flex-wrap items-center gap-2 border-t border-line pt-4">
        {r.replacement_run_id && (
          <Link href={`/report?id=${r.replacement_run_id}`} className={buttonClass("primary")}>
            See the tested fix
          </Link>
        )}
        {r.decision === "restart" ? (
          <Button onClick={() => onRestart(false)} disabled={!!waiting}>
            {waiting ? `Can restart after ${moment(r.restart_after ?? "")}` : "Restart"}
          </Button>
        ) : (
          <Button look="danger" onClick={() => onRestart(true)}>
            Restart anyway
          </Button>
        )}
        {r.replacement_name && <span className="text-[13.5px] text-muted">{r.replacement_name}</span>}
      </div>
    </div>
  );
}
