"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Plus } from "lucide-react";
import { ModelPicker } from "@/components/TeamPicker";
import { Button, Dialog, ErrorNote, Field, inputClass } from "@/components/ui";
import { post, type AiSpace, type AppSettings, type Market, type ModelRef, type StyleId } from "@/lib/api";
import { cn, dollars as money } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { MARKET_NAMES, STYLES } from "./labels";

/** Same as MAX_CAPITAL in the engine: a pot cannot start above the largest single order. */
const MOST = 250_000;

export function NewAiSpace({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const { data: settings } = useApi<AppSettings>("/settings");
  const [name, setName] = useState("AI space");
  const [capital, setCapital] = useState("100");
  const [style, setStyle] = useState<StyleId>("balanced");
  const [floor, setFloor] = useState("10");
  const [markets, setMarkets] = useState<Market[]>(["crypto", "cross_asset", "sectors", "us_index"]);
  const [useCore, setUseCore] = useState(true);
  const [lead, setLead] = useState<ModelRef | null>(null);
  const [partner, setPartner] = useState<ModelRef | null>(null);
  const [pair, setPair] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const now = settings?.ai.active;
  const most = Math.min(MOST, settings?.risk_limits.max_order_notional ?? MOST);

  async function create() {
    setBusy(true);
    setError("");
    try {
      const made = await post<AiSpace>("/missions", {
        name,
        capital: Number(capital),
        style,
        floor: Number(floor) / 100,
        markets,
        idle_money: useCore ? "core" : "cash",
        team: { lead, partner: pair ? partner : null },
      });
      router.push(`/ai-space?id=${made.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start it");
      setBusy(false);
    }
  }

  return (
    <Dialog title="Give an AI some money" onClose={onClose} wide>
      <form
        className="space-y-6"
        onSubmit={(e) => {
          e.preventDefault();
          void create();
        }}
      >
        <p className="max-w-[62ch] text-soft">
          The AI writes strategies, tests them on decades of real prices and trades the ones that pass its checks. The space closes
          permanently if its value falls to the floor. The money is simulated and the prices are real.
        </p>
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Name">
            <input className={inputClass} value={name} maxLength={60} required onChange={(e) => setName(e.target.value)} />
          </Field>
          <Field label="Starting money ($)" hint={`Up to ${money(most)}, the largest single order allowed.`}>
            <input className={inputClass} type="number" min={50} max={most} step="any" value={capital} required onChange={(e) => setCapital(e.target.value)} />
          </Field>
          <Field label="Floor (% of the start)" hint={`Closes at ${money((Number(capital) || 0) * (Number(floor) / 100))}. It never borrows.`}>
            <input className={inputClass} type="number" min={5} max={90} value={floor} required onChange={(e) => setFloor(e.target.value)} />
          </Field>
        </div>

        {settings && (
          <fieldset className="space-y-4">
            <legend className="mb-2 font-semibold">Models</legend>
            <ModelPicker
              label="Lead model"
              ai={settings.ai}
              value={lead}
              empty={`Same as the app (${now?.provider === "builtin" ? "built-in rules" : now?.model || now?.provider})`}
              onChange={setLead}
            />
            {pair ? (
              <div>
                <ModelPicker label="Second model" ai={settings.ai} value={partner} empty="Choose one" onChange={setPartner} />
                <p className="mt-2 text-body text-muted">
                  Each writes its own strategies without seeing the other&apos;s. Either can veto what the other likes.{" "}
                  <button type="button" className="text-soft underline underline-offset-4" onClick={() => setPair(false)}>
                    Use one model
                  </button>
                </p>
              </div>
            ) : (
              <Button small onClick={() => setPair(true)}>
                <Plus className="size-4" aria-hidden /> Add a second model
              </Button>
            )}
          </fieldset>
        )}

        <fieldset>
          <legend className="mb-2 font-semibold">Risk level</legend>
          <div className="grid gap-2 sm:grid-cols-3">
            {STYLES.map((o) => (
              <label key={o.id} className={cn("rounded-md border p-3 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-brand", style === o.id ? "border-ink bg-raised" : "border-line-strong hover:bg-raised/60")}>
                <input type="radio" name="style" className="sr-only" checked={style === o.id} onChange={() => setStyle(o.id)} />
                <span className="block font-medium">{o.label}</span>
                <span className="block text-body text-muted">{o.note}</span>
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset>
          <legend className="mb-2 font-semibold">Markets</legend>
          <div className="flex flex-wrap gap-x-6 gap-y-2">
            {(Object.keys(MARKET_NAMES) as Market[]).map((m) => (
              <label key={m} className="flex items-center gap-2">
                <input
                  type="checkbox"
                  className="size-4 accent-(--ink)"
                  checked={markets.includes(m)}
                  onChange={(e) => setMarkets(e.target.checked ? [...markets, m] : markets.filter((x) => x !== m))}
                />
                {MARKET_NAMES[m]}
              </label>
            ))}
          </div>
        </fieldset>

        {markets.some((m) => m !== "crypto") && (
          <fieldset>
            <legend className="mb-2 font-semibold">Unused money</legend>
            <label className="flex items-center gap-2">
              <input type="checkbox" className="size-4 accent-(--ink)" checked={useCore} onChange={(e) => setUseCore(e.target.checked)} />
              Hold US stocks or bonds with money that no strategy is using
            </label>
            <p className="mt-1 max-w-[62ch] text-body text-muted">
              {useCore
                ? "US stocks (SPY) while they are above their 200-day average, otherwise US government bonds (IEF). From 2019 to 2026 this grew 5.5% a year in a simulation, and just holding SPY 16.1%. A strategy only gets money if its past adds to this."
                : "It stays in cash and earns nothing."}
            </p>
          </fieldset>
        )}

        <ErrorNote>{error}</ErrorNote>
        <div className="flex justify-end gap-2">
          <Button look="quiet" onClick={onClose}>
            Cancel
          </Button>
          <Button look="primary" type="submit" busy={busy} disabled={!markets.length || (pair && !partner)} why={markets.length ? "Choose the second model first" : "Choose at least one market first"}>
            Start with {money(Number(capital) || 0)}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
