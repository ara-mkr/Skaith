"use client";

import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { CHANGES } from "@/lib/changes";
import { useLayout } from "@/lib/layout";

/** What an update changed: shown once, until it is dismissed. Someone new has nothing to compare with, so sees nothing. */
export function Changes({ version }: { version?: string }) {
  const [seen, setSeen] = useLayout<string>("seen.version", "");
  const [old, setOld] = useState(false);
  useEffect(() => {
    if (!version || seen) return;
    let used = false;
    try {
      used = Object.keys(JSON.parse(localStorage.getItem("skaith.layout") ?? "{}")).length > 0;
    } catch {
      // Unreadable choices count as none.
    }
    if (used) setOld(true);
    else setSeen(version);
  }, [version, seen, setSeen]);

  const news = version ? CHANGES[version] : undefined;
  if (!version || !news || seen === version || (!seen && !old)) return null;
  return (
    <aside aria-label="What changed" className="dialog-in fixed bottom-10 left-4 z-40 w-96 max-w-[calc(100%-2rem)] rounded-lg border border-line-strong bg-overlay p-4 shadow-[0_8px_24px_rgb(0_0_0/0.45)] print:hidden">
      <div className="flex items-start justify-between gap-4">
        <h2 className="font-semibold">What changed in {version}</h2>
        <button type="button" aria-label="Dismiss" onClick={() => setSeen(version)} className="text-muted hover:text-ink">
          <X className="size-4" />
        </button>
      </div>
      <ul className="mt-2 list-disc space-y-1 pl-4 text-soft">
        {news.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
    </aside>
  );
}
