"use client";

import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { statusOf } from "@/components/ai-spaces/labels";
import { useToast } from "@/components/ToastProvider";
import { Dialog } from "@/components/ui";
import { useSpaceAct, type SpaceRef } from "@/components/useSpaceMenu";
import { post, type CatalogItem, type Overview } from "@/lib/api";
import { run } from "@/lib/commands";
import { cn } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useLayout } from "@/lib/layout";
import { useLook } from "@/lib/look";
import { useMod } from "@/lib/shortcuts";
import { PLACES } from "./places";

type Group = "Recent" | "Actions" | "Go to" | "Spaces" | "Reports" | "Chart" | "Ask";
interface Option {
  /** Stays the same between openings, so that a choice can be offered again. */
  id: string;
  group: Group;
  label: string;
  hint?: string;
  go: () => void;
}
const ORDER: Group[] = ["Recent", "Actions", "Go to", "Spaces", "Reports", "Chart", "Ask"];
const SYMBOL = "[A-Z0-9.^=-]{1,12}(?:/[A-Z]{3,4})?";

/** Goes anywhere, runs actions, or asks the copilot. What was chosen lately comes first. */
export function Palette({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const toast = useToast();
  const mod = useMod();
  const look = useLook();
  const act = useSpaceAct();
  const [query, setQuery] = useState("");
  const [at, setAt] = useState(0);
  const [recent, setRecent] = useLayout<string>("palette.recent", "");
  const { data } = useApi<Overview>("/overview");
  const catalog = useApi<{ strategies: CatalogItem[] }>("/strategies");

  const known = useMemo<Option[]>(() => {
    const to = (href: string) => () => router.push(href);
    const spaces: SpaceRef[] = [
      ...(data?.ai_spaces ?? []).map((s) => ({
        id: s.id,
        href: `/ai-space?id=${s.id}`,
        name: s.name,
        ai: true,
        state: s.status === "alive" ? ("running" as const) : s.status === "paused" ? ("paused" as const) : ("other" as const),
        real: s.venue === "broker_live",
        invested: s.invested > 0,
        value: s.value,
      })),
      ...(data?.space_rows ?? []).map((s) => ({
        id: s.id,
        href: `/space?id=${s.id}`,
        name: s.name,
        ai: false,
        state: s.status === "running" ? ("running" as const) : s.status === "paused" ? ("paused" as const) : ("other" as const),
        real: s.venue === "broker_live",
        invested: s.holdings.length > 0,
        value: s.equity,
      })),
    ];
    const test = async (s: CatalogItem) => {
      try {
        await post("/research/runs", { strategy_id: s.id });
        // Research picks up a test that is running.
        router.push("/research");
      } catch (e) {
        toast("bad", `Could not test ${s.spec.name}`, e instanceof Error ? e.message : undefined);
      }
    };
    const action = (id: string, label: string, go: () => void, hint?: string): Option => ({ id, group: "Actions", label, go, hint });
    return [
      action("new-space", "New AI space…", () => run("new-space")),
      action("new-strategy", "Build a strategy…", () => run("new-strategy", to("/research"))),
      action("new-conversation", "New conversation", () => run("new-conversation", to("/copilot"))),
      action("hide", look.hidden ? "Show balances" : "Hide balances", () => look.setHidden(!look.hidden)),
      action("shortcuts", "Keyboard shortcuts", () => run("shortcuts"), "?"),
      action("stop", "Stop all trading…", () => run("stop"), `⇧${mod}.`),
      ...spaces
        .filter((s) => s.state === "running" || (s.state === "paused" && !s.real))
        .map((s) => action(`act-${s.id}`, `${s.state === "running" ? "Pause" : "Resume"} ${s.name}`, () => void act(s, s.state === "running" ? "pause" : "resume"))),
      ...(catalog.data?.strategies ?? []).map((s) => action(`test-${s.id}`, `Test ${s.spec.name}`, () => void test(s))),
      ...PLACES.map((p): Option => ({ id: p.href, group: "Go to", label: p.label, hint: p.key && `${mod}${p.key}`, go: to(p.href) })),
      ...(data?.ai_spaces ?? []).map((s): Option => ({ id: s.id, group: "Spaces", label: s.name, hint: statusOf(s).text, go: to(`/ai-space?id=${s.id}`) })),
      ...(data?.space_rows ?? []).map((s): Option => ({ id: s.id, group: "Spaces", label: s.name, go: to(`/space?id=${s.id}`) })),
      ...(data?.recent_runs ?? []).map((r): Option => ({ id: r.id, group: "Reports", label: r.name, go: to(`/report?id=${r.id}`) })),
    ];
    // The rest are stable or only matter when one is chosen.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data, catalog.data, look.hidden, mod]);

  const options = useMemo<Option[]>(() => {
    const q = query.trim();
    if (!q) {
      const lately = recent
        .split("\n")
        .flatMap((id) => known.find((o) => o.id === id) ?? [])
        .slice(0, 4)
        .map((o) => ({ ...o, group: "Recent" as const }));
      const seen = new Set(lately.map((o) => o.id));
      return [...lately, ...known.filter((o) => !seen.has(o.id) && (o.group === "Go to" || o.group === "Spaces" || /^(new-|hide|shortcuts|stop)/.test(o.id)))];
    }
    const words = q.toLowerCase().split(/\s+/);
    const found = known
      .filter((o) => words.every((w) => o.label.toLowerCase().includes(w)))
      .sort((a, b) => ORDER.indexOf(a.group) - ORDER.indexOf(b.group) || Number(b.label.toLowerCase().startsWith(words[0])) - Number(a.label.toLowerCase().startsWith(words[0])));
    const up = q.toUpperCase();
    const pair = up.match(new RegExp(`^COMPARE (${SYMBOL}) (?:WITH|TO|AND|VS) (${SYMBOL})$`));
    const chart = (label: string, href: string): Option => ({ id: href, group: "Chart", label, go: () => router.push(href) });
    if (pair) found.push(chart(`Compare ${pair[1]} with ${pair[2]}`, `/chart?symbol=${encodeURIComponent(pair[1])}&compare=${encodeURIComponent(pair[2])}`));
    else if (new RegExp(`^${SYMBOL}$`).test(up) && up.length <= 8) found.push(chart(`${up} chart`, `/chart?symbol=${encodeURIComponent(up)}`));
    const top = found.slice(0, 11);
    return [...top, { id: "", group: "Ask", label: `Ask the copilot: ${q}`, go: () => router.push(`/copilot?ask=${encodeURIComponent(q)}`) }];
  }, [query, known, recent, router]);

  const choose = (o: Option | undefined) => {
    if (!o) return;
    onClose();
    if (o.id) setRecent([o.id, ...recent.split("\n").filter((id) => id && id !== o.id)].slice(0, 8).join("\n"));
    o.go();
  };

  return (
    <Dialog title="Search" onClose={onClose} still>
      <input
        data-autofocus
        role="combobox"
        aria-expanded
        aria-controls="palette"
        aria-activedescendant={`palette-${at}`}
        autoComplete="off"
        autoCorrect="off"
        spellCheck={false}
        value={query}
        onChange={(e) => {
          setQuery(e.target.value);
          setAt(0);
        }}
        onKeyDown={(e) => {
          const to = (next: number) => {
            setAt(next);
            document.getElementById(`palette-${next}`)?.scrollIntoView({ block: "nearest" });
          };
          if (e.key === "ArrowDown") to(Math.min(at + 1, options.length - 1));
          else if (e.key === "ArrowUp") to(Math.max(at - 1, 0));
          else if (e.key === "Enter") choose(options[at]);
          else return;
          e.preventDefault();
        }}
        placeholder="An action, a space, a symbol or a question"
        aria-label="Search"
        className="h-10 w-full rounded-md border border-line-strong bg-ground px-3 text-section placeholder:text-muted focus:border-ink focus:outline-none"
      />
      <ul id="palette" role="listbox" aria-label="Results" className="mt-2 max-h-96 overflow-y-auto">
        {options.map((o, i) => (
          <li key={`${o.group} ${o.id} ${o.label}`} role="presentation">
            {options[i - 1]?.group !== o.group && <p className="px-2 pt-2 pb-1 text-meta font-medium text-muted">{o.group}</p>}
            <div
              id={`palette-${i}`}
              role="option"
              aria-selected={i === at}
              onPointerMove={() => setAt(i)}
              onClick={() => choose(o)}
              className={cn("flex h-7 items-center justify-between gap-4 rounded px-2", i === at && "bg-line-strong")}
            >
              <span className="truncate">{o.label}</span>
              {o.hint && <span className="shrink-0 text-meta text-muted">{o.hint}</span>}
            </div>
          </li>
        ))}
      </ul>
    </Dialog>
  );
}
