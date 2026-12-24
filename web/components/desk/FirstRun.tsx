"use client";

import Link from "next/link";
import { Check } from "lucide-react";
import { Button, buttonClass } from "@/components/ui";
import type { AIStatus } from "@/lib/api";
import { run } from "@/lib/commands";
import { cn } from "@/lib/format";
import { useApi } from "@/lib/hooks";

/** Three steps on an empty desk. Each is ticked once it is done, and all of it goes when the first space starts. */
export function FirstRun({ tested }: { tested: boolean }) {
  const { data } = useApi<{ ai: AIStatus }>("/copilot");
  const connected = !!data && data.ai.active.provider !== "builtin";
  const steps = [
    {
      title: "Test a strategy",
      body: "Choose a published strategy or build your own. It is tested on decades of real prices.",
      done: tested,
      action: "Open research",
      href: "/research",
    },
    {
      title: "Connect a model",
      body: connected ? `Connected: ${data.ai.active.model}.` : "It writes strategies and answers questions. Without one, built-in rules do the work.",
      done: connected,
      action: "Open model settings",
      href: "/settings?pane=models",
    },
    {
      title: "Start a space",
      body: "An AI space writes, tests and trades its own strategies within a loss limit. To run one strategy yourself, start a space from its report.",
      done: false,
      action: "New AI space…",
    },
  ];
  // Only the next step is loud.
  const next = steps.findIndex((s) => !s.done);
  return (
    <section aria-label="Set up" className="max-w-3xl">
      <h2 className="type-wide mb-3 text-section font-semibold">Set up</h2>
      <ol className="border-t border-line">
        {steps.map((s, i) => {
          const look = i === next ? "primary" : "plain";
          return (
            <li key={s.title} className="flex items-center gap-4 border-b border-line py-3">
              <span className={cn("flex size-5 shrink-0 items-center justify-center", s.done ? "text-up" : "text-muted")}>
                {s.done ? <Check className="size-4" aria-label="Done" strokeWidth={2.5} /> : i + 1}
              </span>
              <span className="min-w-0 flex-1">
                <span className={cn("block font-semibold", s.done && "text-soft")}>{s.title}</span>
                <span className="block text-soft">{s.body}</span>
              </span>
              {s.href ? (
                <Link href={s.href} className={buttonClass(look, true)}>
                  {s.action}
                </Link>
              ) : (
                <Button small look={look} onClick={() => run("new-space")}>
                  {s.action}
                </Button>
              )}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
