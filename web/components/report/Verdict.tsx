"use client";

import { ChevronRight } from "lucide-react";
import { GradeMark, PassMark } from "@/components/ui";
import type { Check, Grade, Report } from "@/lib/api";
import { cn } from "@/lib/format";

/** What to do about it. The checks below say why. */
const ADVICE: Record<Grade, string> = {
  strong: "Good enough to open the sealed data and start paper trading. Past results do not guarantee future ones.",
  promising: "Paper trade it before believing it.",
  weak: "Do not put money behind this version.",
  fail: "Do not trade this.",
};

/** Once the seal is broken, how it did on that data outranks the checks made before it. */
function advice({ verdict, holdout }: Report): string {
  if (holdout && !holdout.passed) return "It failed on data it had never seen. Do not trade this version.";
  if (holdout && (verdict.grade === "strong" || verdict.grade === "promising")) return "It also held up on data it had never seen. Paper trade it next.";
  return ADVICE[verdict.grade];
}

function CheckRow({ check: c }: { check: Check }) {
  return (
    <li className="border-b border-line">
      <details className="group">
        <summary className="type-narrow flex min-h-8 list-none items-center gap-3 py-1 pr-2 hover:bg-raised [&::-webkit-details-marker]:hidden">
          <PassMark passed={c.passed} critical={c.critical} />
          <span className="min-w-0 flex-1">{c.label}</span>
          <span className={cn("shrink-0 text-right", c.passed ? "text-soft" : "text-ink")}>{c.value}</span>
          <ChevronRight className="size-3 shrink-0 text-muted transition-transform duration-100 group-open:rotate-90" aria-hidden />
        </summary>
        <p className="max-w-[62ch] pb-2 pl-7 text-muted">
          Needs {c.threshold}. {c.why}
        </p>
      </details>
    </li>
  );
}

/** The verdict, then every check behind it with the failures first. */
export function Verdict({ report }: { report: Report }) {
  const { checks, verdict } = report;
  const order = [...checks].sort((a, b) => Number(a.passed) - Number(b.passed) || Number(b.critical) - Number(a.critical));
  const half = Math.ceil(order.length / 2);
  return (
    <section aria-label="Verdict">
      <h2>
        <GradeMark grade={verdict.grade} large />
      </h2>
      <p className="mt-2 text-soft">{advice(report)}</p>
      <p className="mt-6 mb-1 font-semibold">
        {checks.filter((c) => c.passed).length} of {checks.length} checks passed
      </p>
      {/* Two lists, so that opening a row on one side does not move the other. */}
      <div className="grid items-start gap-x-10 border-t border-line @3xl:grid-cols-2">
        {[order.slice(0, half), order.slice(half)].map((part, i) => (
          <ul key={i}>
            {part.map((c) => (
              <CheckRow key={c.id} check={c} />
            ))}
          </ul>
        ))}
      </div>
    </section>
  );
}
