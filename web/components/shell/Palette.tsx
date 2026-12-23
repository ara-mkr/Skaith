"use client";

import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { Dialog } from "@/components/ui";
import type { Overview } from "@/lib/api";
import { cn } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { PLACES } from "./places";

export function Palette({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [at, setAt] = useState(0);
  const { data } = useApi<Overview>("/overview");
  const options = useMemo(() => {
    const q = query.trim().toLowerCase();
    const all = [
      ...PLACES.map((n) => ({ label: n.label, note: "Go to", href: n.href })),
      ...(data?.ai_spaces ?? []).map((s) => ({ label: s.name, note: "AI space", href: `/ai-space?id=${s.id}` })),
      ...(data?.space_rows ?? []).map((s) => ({ label: s.name, note: "Space", href: `/space?id=${s.id}` })),
      ...(data?.recent_runs ?? []).map((r) => ({ label: r.name, note: "Report", href: `/report?id=${r.id}` })),
    ].filter((o) => o.label.toLowerCase().includes(q));
    if (q) {
      if (/^[a-z.]{1,6}(\/usd)?$/i.test(q)) {
        const sym = q.toUpperCase();
        all.push({ label: `${sym} chart`, note: "Chart", href: `/chart?symbol=${encodeURIComponent(sym)}` });
      }
      all.push({ label: `Ask: ${query.trim()}`, note: "Copilot", href: `/copilot?ask=${encodeURIComponent(query.trim())}` });
    }
    return all.slice(0, 9);
  }, [query, data]);
  const go = (href: string) => {
    onClose();
    router.push(href);
  };
  return (
    <Dialog title="Go anywhere, or ask" onClose={onClose}>
      <input
        data-autofocus
        autoComplete="off"
        autoCorrect="off"
        spellCheck={false}
        value={query}
        onChange={(e) => {
          setQuery(e.target.value);
          setAt(0);
        }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") setAt((i) => Math.min(i + 1, options.length - 1));
          else if (e.key === "ArrowUp") setAt((i) => Math.max(i - 1, 0));
          else if (e.key === "Enter" && options[at]) go(options[at].href);
          else return;
          e.preventDefault();
        }}
        placeholder="A page, a ticker, or a question"
        aria-label="Search"
        className="h-11 w-full rounded-md border border-line-strong bg-ground px-3 text-section placeholder:text-muted focus:outline-none"
      />
      <ul className="mt-2">
        {options.map((o, i) => (
          <li key={o.href + o.label}>
            <button
              type="button"
              onMouseEnter={() => setAt(i)}
              onClick={() => go(o.href)}
              className={cn("flex w-full items-center justify-between rounded-md px-3 py-2 text-left", i === at && "bg-line-strong")}
            >
              <span className="truncate">{o.label}</span>
              <span className="text-body text-muted">{o.note}</span>
            </button>
          </li>
        ))}
      </ul>
    </Dialog>
  );
}
