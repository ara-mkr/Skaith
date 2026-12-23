"use client";

import type { ReactNode } from "react";
import { cn } from "@/lib/format";

/** On or off, and it takes effect at once. */
export function Switch({ label, on, onChange }: { label: string; on: boolean; onChange: (on: boolean) => void }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      aria-label={label}
      onClick={() => onChange(!on)}
      className="group flex h-7 w-9 shrink-0 items-center justify-center rounded-md"
    >
      <span className={cn("flex h-4 w-7 items-center rounded-full border p-px transition-colors duration-100", on ? "border-soft bg-soft" : "border-muted bg-raised group-hover:border-soft")}>
        <span className={cn("size-3 rounded-full transition-transform duration-100", on ? "translate-x-3 bg-ground" : "bg-muted")} />
      </span>
    </button>
  );
}

/** One setting: its name on the left and its control on the right. */
export function SettingRow({ name, note, children }: { name: string; note?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex min-h-11 items-center justify-between gap-6 border-b border-line py-1.5">
      <div className="min-w-0">
        <p>{name}</p>
        {note && <p className="text-muted">{note}</p>}
      </div>
      {children}
    </div>
  );
}
