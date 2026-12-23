"use client";

import { Plus, Trash2 } from "lucide-react";
import { Button, Select, inputBase } from "@/components/ui";
import { type Condition } from "@/lib/api";
import { cn } from "@/lib/format";
import { PRICE_TYPES } from "./indicators";
import { OperandInput } from "./OperandInput";

export function Conditions({ title, join, rows, onChange, min }: { title: string; join: string; rows: Condition[]; onChange: (c: Condition[]) => void; min: number }) {
  const set = (i: number, c: Condition) => onChange(rows.map((r, k) => (k === i ? c : r)));
  return (
    <fieldset>
      <legend className="mb-1.5 text-body font-medium text-soft">{title}</legend>
      <div className="space-y-2">
        {rows.map((c, i) => {
          const isPrice = PRICE_TYPES.includes(c.left.indicator);
          return (
            <div key={i} className="flex flex-wrap items-center gap-1.5">
              <span className="w-8 text-body text-muted">{i ? join : ""}</span>
              <OperandInput
                name={`${title} ${i + 1}, left side`}
                value={c.left}
                onChange={(left) => {
                  const nowPrice = PRICE_TYPES.includes(left.indicator);
                  set(i, { ...c, left, right: nowPrice === isPrice ? c.right : nowPrice ? { indicator: "sma", window: 200 } : 0 });
                }}
              />
              <Select
                label={`${title} ${i + 1}, comparison`}
                className="w-36"
                value={c.op}
                onChange={(op) => set(i, { ...c, op })}
                options={[
                  { id: "above", label: "is above" },
                  { id: "below", label: "is below" },
                  { id: "crosses_above", label: "crosses above" },
                  { id: "crosses_below", label: "crosses below" },
                ]}
              />
              {typeof c.right === "number" ? (
                <input type="number" step="any" aria-label={`${title} ${i + 1}, value`} className={cn(inputBase, "w-24")} value={c.right} onChange={(e) => set(i, { ...c, right: Number(e.target.value) })} />
              ) : (
                <OperandInput name={`${title} ${i + 1}, right side`} value={c.right} allowed={PRICE_TYPES} onChange={(right) => set(i, { ...c, right })} />
              )}
              {rows.length > min && (
                <button type="button" aria-label="Remove this condition" className="p-1.5 text-muted hover:text-down" onClick={() => onChange(rows.filter((_, k) => k !== i))}>
                  <Trash2 className="size-4" />
                </button>
              )}
            </div>
          );
        })}
        {rows.length < 6 && (
          <Button small look="quiet" onClick={() => onChange([...rows, { left: { indicator: "price" }, op: "above", right: { indicator: "sma", window: 200 } }])}>
            <Plus className="size-4" aria-hidden /> Add a condition
          </Button>
        )}
      </div>
    </fieldset>
  );
}
