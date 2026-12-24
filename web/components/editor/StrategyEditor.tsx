"use client";

import { useEffect, useState } from "react";
import { Rules } from "@/components/Rules";
import { Button, Dialog, Field, Select, inputClass } from "@/components/ui";
import { post, type Spec } from "@/lib/api";
import { Conditions } from "./Conditions";
import { fraction, percent } from "./percent";

/** Edit a strategy with live validation; the server explains it back in words. */
export function StrategyEditor({ start, onClose, onTest }: { start: Spec; onClose: () => void; onTest: (spec: Spec) => void }) {
  const [spec, setSpec] = useState<Spec>(start);
  const [symbols, setSymbols] = useState(start.universe.join(", "));
  const [check, setCheck] = useState<{ valid: boolean; errors: { field: string; message: string }[]; rules: string[]; warning: string } | null>(null);
  const patch = (p: Partial<Spec>) => setSpec((s) => ({ ...s, ...p }));

  useEffect(() => {
    const timer = setTimeout(() => {
      post<typeof check>("/research/validate", { spec }).then(setCheck).catch(() => {});
    }, 250);
    return () => clearTimeout(timer);
  }, [spec]);

  const sig = spec.signal;
  return (
    <Dialog title="Edit strategy" onClose={onClose} wide>
      <div className="space-y-5">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Name">
            <input className={inputClass} value={spec.name} onChange={(e) => patch({ name: e.target.value })} />
          </Field>
          <Field label="Symbols" hint="Separated by commas. Crypto looks like BTC/USD.">
            <input
              className={inputClass}
              value={symbols}
              onChange={(e) => {
                setSymbols(e.target.value);
                const universe = e.target.value.split(/[,\s]+/).map((s) => s.toUpperCase()).filter(Boolean);
                patch({ universe, benchmark: universe[0]?.includes("/") ? "BTC/USD" : "SPY" });
              }}
            />
          </Field>
        </div>
        {sig.kind === "rules" && (
          <>
            <Conditions title="Buy when" join="and" min={1} rows={sig.entry ?? []} onChange={(entry) => patch({ signal: { ...sig, entry } })} />
            <Conditions title="Sell when" join="or" min={0} rows={sig.exit ?? []} onChange={(exit) => patch({ signal: { ...sig, exit } })} />
          </>
        )}
        {sig.kind === "rotation" && (
          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="Look back over" hint="Days, separated by commas">
              <input
                className={inputClass}
                defaultValue={(sig.scores ?? []).map((s) => s.lookback).join(", ")}
                onChange={(e) => patch({ signal: { ...sig, scores: e.target.value.split(/[,\s]+/).filter(Boolean).map((d) => ({ lookback: Number(d) })) } })}
              />
            </Field>
            <Field label="Hold the best">
              <input type="number" min={1} max={20} className={inputClass} value={sig.top_k ?? 1} onChange={(e) => patch({ signal: { ...sig, top_k: Number(e.target.value) } })} />
            </Field>
            <Field label="Skip the latest" hint="Days">
              <input type="number" min={0} max={60} className={inputClass} value={sig.skip ?? 0} onChange={(e) => patch({ signal: { ...sig, skip: Number(e.target.value) } })} />
            </Field>
          </div>
        )}
        <div className="grid gap-4 sm:grid-cols-4">
          <Field label="Stop loss %">
            <input type="number" className={inputClass} placeholder="None" value={percent(spec.exits.stop_loss)} onChange={(e) => patch({ exits: { ...spec.exits, stop_loss: fraction(e.target.value) } })} />
          </Field>
          <Field label="Trailing stop %">
            <input type="number" className={inputClass} placeholder="None" value={percent(spec.exits.trailing_stop)} onChange={(e) => patch({ exits: { ...spec.exits, trailing_stop: fraction(e.target.value) } })} />
          </Field>
          <Field label="Volatility cap %">
            <input type="number" className={inputClass} placeholder="None" value={percent(spec.sizing.target_volatility)} onChange={(e) => patch({ sizing: { ...spec.sizing, target_volatility: fraction(e.target.value) } })} />
          </Field>
          <Field label="Review">
            <Select
              label="Review"
              className="w-full"
              value={spec.rebalance}
              onChange={(rebalance) => patch({ rebalance })}
              options={[
                { id: "daily", label: "Every day" },
                { id: "weekly", label: "Every week" },
                { id: "monthly", label: "Every month" },
              ]}
            />
          </Field>
        </div>
        <div className="grid gap-4 sm:grid-cols-4">
          <Field label="Position sizes">
            <Select
              label="Position sizes"
              className="w-full"
              value={spec.sizing.method}
              onChange={(method) => patch({ sizing: { ...spec.sizing, method } })}
              options={[
                { id: "equal", label: "Equal" },
                { id: "inverse_vol", label: "Smaller when riskier" },
              ]}
            />
          </Field>
          <label className="flex items-end gap-2.5 pb-2 sm:col-span-3">
            <input
              type="checkbox"
              className="size-4 accent-(--ink)"
              checked={spec.regime !== null}
              onChange={(e) =>
                patch({
                  regime: e.target.checked
                    ? { symbol: spec.benchmark, conditions: [{ left: { indicator: "price" }, op: "above", right: { indicator: "sma", window: 200 } }] }
                    : null,
                })
              }
            />
            Hold cash while {spec.benchmark} is below its 200-day average
          </label>
        </div>
        <div className="rounded-md border border-line bg-ground p-4" aria-live="polite">
          {check?.valid ? (
            <>
              <Rules rules={check.rules} />
              {check.warning && <p className="mt-3 dot text-soft [--dot:var(--warn)]">{check.warning}</p>}
            </>
          ) : (
            <ul className="space-y-1 text-down">
              {check?.errors.slice(0, 4).map((e) => (
                <li key={e.field + e.message}>{e.message}</li>
              ))}
            </ul>
          )}
        </div>
        <div className="flex justify-end gap-2">
          <Button look="quiet" onClick={onClose}>
            Cancel
          </Button>
          <Button look="primary" disabled={!check?.valid} why={check ? "Fix the problems listed above first" : "Still checking the rules"} onClick={() => onTest(spec)}>
            Test strategy
          </Button>
        </div>
      </div>
    </Dialog>
  );
}
