"use client";

import { Select, inputBase } from "@/components/ui";
import { type Operand } from "@/lib/api";
import { cn } from "@/lib/format";
import { DEFAULT_WINDOW, INDICATORS, NO_WINDOW } from "./indicators";

export function OperandInput({ value, onChange, allowed, name }: { value: Operand; onChange: (o: Operand) => void; allowed?: string[]; name: string }) {
  return (
    <span className="flex gap-1.5">
      <Select
        label={name}
        className="w-40"
        value={value.indicator}
        onChange={(indicator) => onChange({ indicator, ...(NO_WINDOW.includes(indicator) ? {} : { window: DEFAULT_WINDOW[indicator] }) })}
        options={INDICATORS.filter(([id]) => !allowed || allowed.includes(id)).map(([id, label]) => ({ id, label }))}
      />
      {!NO_WINDOW.includes(value.indicator) && (
        <input
          type="number"
          aria-label={`${name} days`}
          title="Days"
          className={cn(inputBase, "w-20")}
          min={2}
          max={400}
          value={value.window ?? ""}
          onChange={(e) => onChange({ ...value, window: Number(e.target.value) })}
        />
      )}
      {value.multiplier !== undefined && value.multiplier !== 1 && (
        <button
          type="button"
          className="px-1 text-body text-soft hover:text-ink"
          title="Click to remove this offset"
          onClick={() => onChange({ ...value, multiplier: 1 })}
        >
          {value.multiplier > 1 ? "plus" : "minus"} {Number((Math.abs(value.multiplier - 1) * 100).toFixed(1))}%
        </button>
      )}
    </span>
  );
}
