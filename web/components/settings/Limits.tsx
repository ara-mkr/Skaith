"use client";

import { useEffect, useState } from "react";
import { Button, Field, Section, inputClass } from "@/components/ui";
import type { AppSettings, RiskLimits } from "@/lib/api";
import { cn } from "@/lib/format";
import type { Save } from "./save";

const FIELDS: [keyof RiskLimits & string, string, string, number][] = [
  ["max_daily_loss_pct", "Stop buying after losing in a day (%)", "Across all spaces", 100],
  ["max_drawdown_pct", "Stop everything when down (%)", "From the highest total value", 100],
  ["max_position_pct", "Most in one symbol (%)", "Of the whole desk", 100],
  ["max_order_notional", "Largest single order ($)", "Bigger ones are refused", 1],
];

export function Limits({ data, save }: { data: AppSettings; save: Save }) {
  const limits = data.risk_limits;
  const [draft, setDraft] = useState(limits);
  const [passcode, setPasscode] = useState("");
  useEffect(() => setDraft(limits), [limits]);
  const looser = FIELDS.some(([k]) => Number(draft[k]) > Number(limits[k]));
  const changed = FIELDS.some(([k]) => Number(draft[k]) !== Number(limits[k]));
  return (
    <Section title="Loss limits" note="These apply to all spaces together, on top of each space's own limit.">
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          void save("/settings/risk", { limits: draft, confirm_loosen: looser, passcode }, "Limits saved").then(() => setPasscode(""));
        }}
      >
        <div className="grid grid-cols-2 gap-4">
          {FIELDS.map(([key, label, hint, scale]) => (
            <Field key={key} label={label} hint={hint}>
              <input
                type="number"
                step="any"
                min={0.1}
                className={inputClass}
                value={Number((Number(draft[key]) * scale).toFixed(4))}
                onChange={(e) => setDraft({ ...draft, [key]: Number(e.target.value) / scale })}
              />
            </Field>
          ))}
        </div>
        {looser && (
          <div>
            <p className="dot mb-2 [--dot:var(--warn)]">This allows bigger losses than before.</p>
            {data.passcode_set && (
              <Field label="Passcode">
                <input type="password" autoComplete="off" className={cn(inputClass, "max-w-60")} value={passcode} onChange={(e) => setPasscode(e.target.value)} />
              </Field>
            )}
          </div>
        )}
        <Button type="submit" look={looser ? "danger" : "plain"} disabled={!changed} title={changed ? undefined : "Nothing has changed"}>
          {looser ? "Allow bigger losses" : "Save limits"}
        </Button>
      </form>
    </Section>
  );
}
