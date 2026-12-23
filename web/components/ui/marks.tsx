"use client";

import { AlertTriangle, Check, X } from "lucide-react";
import type { Grade } from "@/lib/api";
import { cn } from "@/lib/format";

const GRADES: Record<Grade, { label: string; bars: number; cls: string }> = {
  fail: { label: "Does not hold up", bars: 1, cls: "text-down" },
  weak: { label: "Weak", bars: 2, cls: "text-warn" },
  promising: { label: "Promising", bars: 3, cls: "text-strategy" },
  strong: { label: "Strong", bars: 4, cls: "text-up" },
};

/** Evidence grade as a four-step meter plus words, so it never relies on colour. */
export function GradeMark({ grade, className, large }: { grade: Grade | ""; className?: string; large?: boolean }) {
  if (!grade) return <span className={cn("text-muted", className)}>Not tested</span>;
  const g = GRADES[grade];
  return (
    <span className={cn("inline-flex items-center whitespace-nowrap", large ? "type-wide gap-3 text-figure font-medium" : "gap-2", g.cls, className)}>
      <span aria-hidden className={cn("flex items-end", large ? "gap-[3px]" : "gap-[2px]")}>
        {[1, 2, 3, 4].map((n) => (
          <span
            key={n}
            className={cn(large ? "w-[5px] rounded-[1px]" : "w-[3px] rounded-[1px]", n <= g.bars ? "bg-current" : "bg-line-strong")}
            style={{ height: (4 + n * 2) * (large ? 1.75 : 1) }}
          />
        ))}
      </span>
      {g.label}
    </span>
  );
}

export function PassMark({ passed, critical = false }: { passed: boolean; critical?: boolean }) {
  const Icon = passed ? Check : critical ? X : AlertTriangle;
  return (
    <Icon
      className={cn("size-4 shrink-0", passed ? "text-up" : critical ? "text-down" : "text-warn")}
      aria-label={passed ? "Passed" : "Failed"}
      strokeWidth={2.5}
    />
  );
}
