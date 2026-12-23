"use client";

import { Search, X } from "lucide-react";
import { useRef } from "react";
import { useCommand } from "@/lib/commands";
import { useMod } from "@/lib/shortcuts";

/** Filters the table in view. The find shortcut puts the cursor in it, and Escape empties it. */
export function Find({ value, onChange, label }: { value: string; onChange: (value: string) => void; label: string }) {
  const box = useRef<HTMLInputElement>(null);
  const mod = useMod();
  useCommand("find", () => {
    box.current?.focus();
    box.current?.select();
  });
  return (
    <span className="relative flex items-center">
      <Search className="pointer-events-none absolute left-2 size-3.5 text-muted" aria-hidden />
      <input
        ref={box}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key !== "Escape") return;
          onChange("");
          e.currentTarget.blur();
        }}
        aria-label={label}
        placeholder="Filter"
        title={`${label}  ${mod}F`}
        autoComplete="off"
        spellCheck={false}
        className="h-7 w-36 rounded-md border border-line-strong bg-raised pr-6 pl-7 placeholder:text-muted focus:border-ink focus:outline-none"
      />
      {value && (
        <button type="button" aria-label="Clear the filter" onClick={() => onChange("")} className="absolute right-1 flex size-5 items-center justify-center rounded text-muted hover:text-ink">
          <X className="size-3" aria-hidden />
        </button>
      )}
    </span>
  );
}
