"use client";

import { useEffect, useState } from "react";
import { cn } from "@/lib/format";

/** A figure that is copied when pressed, and says so for a moment. */
export function CopyNumber({ value, children, className }: { value: number; children: string; className?: string }) {
  const [done, setDone] = useState(false);
  useEffect(() => {
    if (!done) return;
    const timer = setTimeout(() => setDone(false), 1500);
    return () => clearTimeout(timer);
  }, [done]);
  // Hidden balances stay hidden: there is nothing to copy.
  if (children.includes("•")) return <span className={className}>{children}</span>;
  return (
    <span className="relative inline-block">
      <button
        type="button"
        title="Copy"
        onClick={() =>
          navigator.clipboard
            .writeText(value.toFixed(2))
            .then(() => setDone(true))
            .catch(() => {
              // Without permission for the clipboard, the figure can still be selected by hand.
            })
        }
        className={cn("select-text", className)}
      >
        {children}
      </button>
      <span role="status" className={cn("absolute top-1/2 left-full ml-2 -translate-y-1/2 rounded bg-overlay px-2 text-meta font-normal tracking-normal text-ink", !done && "hidden")}>
        {done && "Copied"}
      </span>
    </span>
  );
}
