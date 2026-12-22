"use client";

import { useEffect, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { Rules } from "@/components/Rules";
import { Button, Dialog, Field, inputBase, inputClass } from "@/components/ui";
import { post, type Condition, type Operand, type Spec } from "@/lib/api";
import { cn } from "@/lib/format";

const PRICE_TYPES = ["price", "sma", "ema", "highest", "lowest"];
const NO_WINDOW = ["price", "ibs"];
const INDICATORS: [string, string][] = [
  ["price", "Price"],
  ["sma", "Average price"],
  ["ema", "Exponential average"],
  ["highest", "Previous high"],
  ["lowest", "Previous low"],
  ["roc", "Return"],
  ["rsi", "RSI"],
  ["zscore", "Z-score"],
  ["volatility", "Volatility"],
  ["drawdown", "Drop from high"],
  ["atr_pct", "Daily range"],
  ["volume_ratio", "Volume vs average"],
  ["ibs", "Place in day's range"],
];
const DEFAULT_WINDOW: Record<string, number> = { sma: 200, ema: 50, highest: 55, lowest: 20, roc: 126, rsi: 2, zscore: 20, volatility: 20, drawdown: 252, atr_pct: 14, volume_ratio: 20 };

function OperandInput({ value, onChange, allowed, name }: { value: Operand; onChange: (o: Operand) => void; allowed?: string[]; name: string }) {
  return (
    <span className="flex gap-1.5">
      <select
        aria-label={name}
        className={cn(inputBase, "w-40")}
        value={value.indicator}
        onChange={(e) => {
          const indicator = e.target.value;
          onChange({ indicator, ...(NO_WINDOW.includes(indicator) ? {} : { window: DEFAULT_WINDOW[indicator] }) });
        }}
      >
        {INDICATORS.filter(([id]) => !allowed || allowed.includes(id)).map(([id, label]) => (
          <option key={id} value={id}>
            {label}
          </option>
        ))}
      </select>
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
          className="px-1 text-[13px] text-soft hover:text-ink"
          title="Click to remove this offset"
          onClick={() => onChange({ ...value, multiplier: 1 })}
        >
          {value.multiplier > 1 ? "plus" : "minus"} {Number((Math.abs(value.multiplier - 1) * 100).toFixed(1))}%
        </button>
      )}
    </span>
  );
}

function Conditions({ title, join, rows, onChange, min }: { title: string; join: string; rows: Condition[]; onChange: (c: Condition[]) => void; min: number }) {
  const set = (i: number, c: Condition) => onChange(rows.map((r, k) => (k === i ? c : r)));
  return (
    <fieldset>
      <legend className="mb-1.5 text-[13px] font-medium text-soft">{title}</legend>
      <div className="space-y-2">
        {rows.map((c, i) => {
          const isPrice = PRICE_TYPES.includes(c.left.indicator);
          return (
            <div key={i} className="flex flex-wrap items-center gap-1.5">
              <span className="w-8 text-[13px] text-muted">{i ? join : ""}</span>
              <OperandInput
                name={`${title} ${i + 1}, left side`}
                value={c.left}
                onChange={(left) => {
                  const nowPrice = PRICE_TYPES.includes(left.indicator);
                  set(i, { ...c, left, right: nowPrice === isPrice ? c.right : nowPrice ? { indicator: "sma", window: 200 } : 0 });
                }}
              />
              <select aria-label={`${title} ${i + 1}, comparison`} className={cn(inputBase, "w-36")} value={c.op} onChange={(e) => set(i, { ...c, op: e.target.value as Condition["op"] })}>
                <option value="above">is above</option>
                <option value="below">is below</option>
                <option value="crosses_above">crosses above</option>
                <option value="crosses_below">crosses below</option>
              </select>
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

const percent = (v: number | null) => (v === null ? "" : String(Number((v * 100).toFixed(2))));
const fraction = (s: string) => (s === "" ? null : Number(s) / 100);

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
            <select className={inputClass} value={spec.rebalance} onChange={(e) => patch({ rebalance: e.target.value as Spec["rebalance"] })}>
              <option value="daily">Every day</option>
              <option value="weekly">Every week</option>
              <option value="monthly">Every month</option>
            </select>
          </Field>
        </div>
        <div className="grid gap-4 sm:grid-cols-4">
          <Field label="Position sizes">
            <select className={inputClass} value={spec.sizing.method} onChange={(e) => patch({ sizing: { ...spec.sizing, method: e.target.value as "equal" } })}>
              <option value="equal">Equal</option>
              <option value="inverse_vol">Smaller when riskier</option>
            </select>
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
              {check.warning && <p className="mt-3 border-l-2 border-warn pl-3 text-soft">{check.warning}</p>}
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
          <Button look="primary" disabled={!check?.valid} onClick={() => onTest(spec)}>
            Test strategy
          </Button>
        </div>
      </div>
    </Dialog>
  );
}
