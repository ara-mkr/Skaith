"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Plus } from "lucide-react";
import { ModelPicker } from "@/components/TeamPicker";
import { Button, Dialog, ErrorNote, Field, Tabs, inputClass } from "@/components/ui";
import { post, type AiSpace, type AiSpaceMoney, type AppSettings, type Market, type ModelRef, type StyleId } from "@/lib/api";
import { cn, money } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { MARKET_NAMES, STYLES } from "./labels";
import { RealMoney, type Consent } from "./RealMoney";

/** Same as MAX_CAPITAL in the engine: a pot cannot start above the largest single order. */
const MOST = 250_000;
/** Same as MIN_CAPITAL in the engine. Brokers refuse to buy for less than $1. */
const LEAST = 2;
const NO_CONSENT: Consent = { accepts_risk: false, phrase: "", passcode: "" };

export function NewAiSpace({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const { data: settings } = useApi<AppSettings>("/settings");
  const [name, setName] = useState("Seed money");
  const [capital, setCapital] = useState("100");
  const [style, setStyle] = useState<StyleId>("balanced");
  const [floor, setFloor] = useState("10");
  const [markets, setMarkets] = useState<Market[]>(["crypto", "cross_asset", "sectors", "us_index"]);
  const [lead, setLead] = useState<ModelRef | null>(null);
  const [partner, setPartner] = useState<ModelRef | null>(null);
  const [pair, setPair] = useState(false);
  const [real, setReal] = useState(false);
  const [consent, setConsent] = useState(NO_CONSENT);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const now = settings?.ai.active;
  const open = real ? markets.filter((m) => m !== "crypto") : markets;
  const query = open.map((m) => `markets=${m}`).join("&");
  const account = useApi<AiSpaceMoney>(real && query ? `/missions/real-money?${query}` : null);
  const limit = Math.min(MOST, settings?.risk_limits.max_order_notional ?? MOST);
  const most = real && account.data?.ready ? Math.min(limit, account.data.free) : limit;
  const agreed = !real || (!!account.data?.ready && consent.accepts_risk && consent.phrase === account.data.phrase && !!consent.passcode);

  async function create() {
    setBusy(true);
    setError("");
    try {
      const made = await post<AiSpace>("/missions", {
        name,
        capital: Number(capital),
        style,
        floor: Number(floor) / 100,
        markets: open,
        team: { lead, partner: pair ? partner : null },
        ...(real && { venue: "broker_live", ...consent }),
      });
      router.push(`/ai-space?id=${made.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start it");
      setBusy(false);
    }
  }

  return (
    <Dialog title="New AI space" onClose={onClose} wide>
      <form
        className="space-y-6"
        onSubmit={(e) => {
          e.preventDefault();
          void create();
        }}
      >
        <p className="max-w-[62ch] text-soft">
          It writes strategies, tests them on decades of real prices and trades the ones that hold up. If it falls to its floor, it is
          shut down for good.
        </p>
        <div>
          <Tabs
            value={real ? "real" : "practice"}
            label="Which money"
            onChange={(v) => {
              setReal(v === "real");
              setConsent(NO_CONSENT);
            }}
            options={[
              { id: "practice", label: "Practice money" },
              { id: "real", label: "Real money" },
            ]}
          />
          {!real && <p className="mt-2 text-body text-muted">Simulated dollars on real prices. You cannot lose real money.</p>}
        </div>
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Name">
            <input className={inputClass} value={name} maxLength={60} required onChange={(e) => setName(e.target.value)} />
          </Field>
          <Field label="Starting money ($)" hint={`${money(LEAST)} to ${money(most)}. ${Number(capital) < 50 ? "Small amounts often cannot be split between strategies." : ""}`}>
            <input className={inputClass} type="number" min={LEAST} max={most} step="any" value={capital} required onChange={(e) => setCapital(e.target.value)} />
          </Field>
          <Field label="Shut down when this is left (%)" hint={`At ${money(Math.max(1, (Number(capital) || 0) * (Number(floor) / 100)))}. It cannot borrow, so it never owes.`}>
            <input className={inputClass} type="number" min={5} max={90} value={floor} required onChange={(e) => setFloor(e.target.value)} />
          </Field>
        </div>

        {settings && (
          <fieldset className="space-y-4">
            <legend className="mb-2 font-semibold">Who runs it</legend>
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
                <Plus className="size-4" aria-hidden /> Connect a second model
              </Button>
            )}
          </fieldset>
        )}

        <fieldset>
          <legend className="mb-2 font-semibold">How hard it pushes</legend>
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
          <legend className="mb-2 font-semibold">What it may trade</legend>
          <div className="flex flex-wrap gap-x-6 gap-y-2">
            {(Object.keys(MARKET_NAMES) as Market[]).filter((m) => !real || m !== "crypto").map((m) => (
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
          {real && <p className="mt-2 text-body text-muted">Crypto cannot use real money yet.</p>}
        </fieldset>

        {real && open.length > 0 && <RealMoney data={account.data} error={account.error} consent={consent} onChange={setConsent} />}

        <ErrorNote>{error}</ErrorNote>
        <div className="flex justify-end gap-2">
          <Button look="quiet" onClick={onClose}>
            Cancel
          </Button>
          <Button look={real ? "destroy" : "primary"} type="submit" busy={busy} disabled={!open.length || (pair && !partner) || !agreed}>
            Start with {money(Number(capital) || 0)}{real ? " of real money" : ""}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
