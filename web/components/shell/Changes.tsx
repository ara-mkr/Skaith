"use client";

import { useEffect, useRef } from "react";
import { X } from "lucide-react";
import type { Overview } from "@/lib/api";
import { CHANGES, noteFor } from "@/lib/changes";
import { useLayout } from "@/lib/layout";

/** What an update changed: shown once, until it is dismissed. */
export function Changes({ data }: { data: Overview | null }) {
  const [seen, setSeen] = useLayout<string>("seen.version", "");
  // Settled when the app opens, so that work done today does not make someone new look like someone who updated.
  const used = useRef<boolean | null>(null);
  if (data && used.current === null) used.current = data.spaces > 0 || data.ai_spaces.length > 0 || data.recent_runs.length > 0;
  const version = data?.version ?? "";
  const note = version ? noteFor(version, seen, !!used.current) : "none";
  useEffect(() => {
    if (note === "remember") setSeen(version);
  }, [note, version, setSeen]);

  if (note !== "show") return null;
  return (
    <aside aria-label="What changed" className="dialog-in fixed bottom-10 left-4 z-40 w-96 max-w-[calc(100%-2rem)] rounded-lg border border-line-strong bg-overlay p-4 shadow-[0_8px_24px_rgb(0_0_0/0.45)] print:hidden">
      <div className="flex items-start justify-between gap-4">
        <h2 className="font-semibold">What changed in {version}</h2>
        <button type="button" aria-label="Dismiss" onClick={() => setSeen(version)} className="text-muted hover:text-ink">
          <X className="size-4" />
        </button>
      </div>
      <ul className="mt-2 list-disc space-y-1 pl-4 text-soft">
        {CHANGES[version].map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
    </aside>
  );
}
