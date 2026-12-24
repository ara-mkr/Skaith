"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import type { AIStatus, Overview } from "@/lib/api";
import { cn } from "@/lib/format";
import { useApi } from "@/lib/hooks";

/** The desk looks at prices every 30 seconds, so three minutes without an update means something is wrong. */
const STALE = 180;

function span(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  if (s < 60) return `${s} s`;
  if (s < 3600) return `${Math.floor(s / 60)} min`;
  if (s < 86_400) return `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min`;
  return `${Math.floor(s / 86_400)} d ${Math.floor((s % 86_400) / 3600)} h`;
}

function engine(data: Overview, error: string): { text: string; title: string; cls: string } {
  if (error) return { text: "Engine not answering", title: error, cls: "dot text-down [--dot:var(--down)]" };
  if (data.halted) return { text: "Trading stopped", title: data.halt_reason || "Stopped by you", cls: "dot text-down [--dot:var(--down)]" };
  if (data.desk.problem) return { text: "Engine has a problem", title: data.desk.problem, cls: "dot text-warn [--dot:var(--warn)]" };
  if (!data.desk.primary) return { text: "Watching only", title: "Another window is doing the trading", cls: "dot" };
  if (data.running) return { text: "Engine trading", title: `${data.running} running`, cls: "dot [--dot:var(--brand)]" };
  return { text: "Engine idle", title: "No space is running", cls: "dot" };
}

export function StatusBar({ data, error }: { data: Overview | null; error: string }) {
  const ai = useApi<{ ai: AIStatus }>("/copilot");
  const [now, setNow] = useState(0);
  useEffect(() => {
    const tick = () => setNow(Date.now());
    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, []);

  const age = data?.desk.last_update ? (now - Date.parse(data.desk.last_update)) / 1000 : null;
  const live = data?.space_rows.some((s) => s.venue === "broker_live");
  const state = data ? engine(data, error) : error ? engine({} as Overview, error) : null;
  const model = ai.data?.ai.active;
  const items = [
    data && { key: "mode", href: "/settings?pane=broker", text: live ? "Real money" : "Paper money", title: "Broker settings", cls: live ? "text-warn" : "" },
    data &&
      now > 0 && {
        key: "prices",
        href: "/activity",
        text: age === null ? "Waiting for prices" : `Prices ${span(age)} ago`,
        title: "When the desk last checked prices",
        cls: age !== null && age > STALE ? "text-warn" : "",
      },
    data &&
      now > 0 && {
        key: "market",
        href: "/chart",
        text: `US market ${data.market.open ? "closes" : "opens"} in ${span((Date.parse(data.market.changes_at) - now) / 1000)}`,
        title: new Date(data.market.changes_at).toLocaleString("en-GB", { weekday: "long", hour: "2-digit", minute: "2-digit", timeZoneName: "short" }),
        cls: "",
      },
    state && { key: "engine", href: "/activity", ...state },
    model && { key: "model", href: "/settings?pane=models", text: model.provider === "builtin" ? "Built-in assistant" : model.model, title: "The model in use", cls: "ml-auto" },
    data && { key: "version", href: "/settings?pane=about", text: data.version, title: `Version ${data.version}`, cls: model ? "" : "ml-auto" },
  ].filter((i) => !!i);

  return (
    <footer aria-label="Status" className="flex h-6 shrink-0 items-center gap-5 overflow-hidden border-t border-line bg-sidebar px-4 text-axis font-medium whitespace-nowrap text-muted select-none print:hidden">
      {items.map((i) => (
        <Link key={i.key} href={i.href} title={i.title} className={cn("cursor-default hover:text-ink", i.cls)}>
          {i.text}
        </Link>
      ))}
    </footer>
  );
}
