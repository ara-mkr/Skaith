"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Plus } from "lucide-react";
import { Spark } from "@/components/charts";
import { LifeLine } from "@/components/LifeLine";
import { ModelPicker } from "@/components/TeamPicker";
import { Button, Dialog, ErrorNote, Field, inputClass } from "@/components/ui";
import { post, type AiSpace, type AiSpaceRow, type AppSettings, type Market, type ModelRef, type StyleId } from "@/lib/api";
import { cn, money, pctChange, tone } from "@/lib/format";
import { useApi } from "@/lib/hooks";

export const MARKET_NAMES: Record<Market, string> = {
  crypto: "Crypto",
  cross_asset: "Stocks, bonds, gold and more",
  sectors: "US sectors",
  us_index: "US index funds",
};
const STYLES: { id: StyleId; label: string; note: string }[] = [
  { id: "careful", label: "Careful", note: "Small swings. Drops a strategy after a 15% fall." },
  { id: "balanced", label: "Balanced", note: "Medium swings. Drops a strategy after a 25% fall." },
  { id: "bold", label: "Bold", note: "Always all in. Drops a strategy after a 40% fall." },
];

export function statusOf(s: AiSpaceRow): { text: string; cls: string } {
  if (s.status === "dead") return { text: "Shut down", cls: "text-down" };
  if (s.status === "cashed_out") return { text: "Cashed out", cls: "text-muted" };
  if (s.status === "paused") return { text: "Paused", cls: "text-muted" };
  if (s.stage) return { text: "Thinking", cls: "text-strategy" };
  if (s.invested > 0) return { text: "Trading", cls: "text-up" };
  if (s.strategies.length) return { text: "Waiting for its moment", cls: "text-soft" };
  return { text: "Waiting in cash", cls: "text-soft" };
}

function Card({ s }: { s: AiSpaceRow }) {
  const st = statusOf(s);
  return (
    <Link href={`/ai-space?id=${s.id}`} className={cn("block rounded-lg border border-line bg-panel p-5 transition-colors hover:border-line-strong", s.status === "dead" && "opacity-75")}>
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <p className="truncate font-semibold">{s.name}</p>
          <p className="truncate text-[13px] text-muted">{s.team.length ? s.team.join(" + ") : "Built-in rules"}</p>
        </div>
        <span className={cn("shrink-0 text-[13.5px] font-medium", st.cls, s.stage && s.status === "alive" && "working")}>{st.text}</span>
      </div>
      <div className="mt-4 flex items-end justify-between gap-4">
        <p className="type-wide text-[26px] leading-none font-semibold">
          {money(s.value)}
          <span className={cn("ml-2 text-[15px]", tone(s.total_return))}>{pctChange(s.total_return)}</span>
        </p>
        <Spark values={s.spark} className="h-8 w-24" tint={s.total_return >= 0 ? "var(--up)" : "var(--down)"} />
      </div>
      <div className="mt-4">
        <LifeLine space={s} labels={false} />
      </div>
      <p className="mt-3 truncate text-[13.5px] text-soft">
        {s.status === "dead" ? s.end_reason : s.stage || (s.strategies.length ? s.strategies.join(", ") : "Nothing it trusts yet")}
      </p>
    </Link>
  );
}

export function AiSpaceCards({ rows }: { rows: AiSpaceRow[] }) {
  return (
    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
      {rows.map((s) => (
        <Card key={s.id} s={s} />
      ))}
    </div>
  );
}

/** Same as MAX_CAPITAL in the engine: a pot cannot start above the largest single order. */
const MOST = 250_000;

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
          It writes strategies, tests them on decades of real prices and trades the ones that hold up. If it falls to its floor, it is
          shut down for good. The money is simulated and the prices are real.
        </p>
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Name">
            <input className={inputClass} value={name} maxLength={60} required onChange={(e) => setName(e.target.value)} />
          </Field>
          <Field label="Starting money ($)" hint={`Up to ${money(most)}, the largest single order allowed.`}>
            <input className={inputClass} type="number" min={50} max={most} step="any" value={capital} required onChange={(e) => setCapital(e.target.value)} />
          </Field>
          <Field label="Shut down when this is left (%)" hint={`At ${money((Number(capital) || 0) * (Number(floor) / 100))}. It cannot borrow, so it never owes.`}>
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
                <p className="mt-2 text-[13px] text-muted">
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
              <label key={o.id} className={cn("cursor-pointer rounded-md border p-3 has-focus-visible:outline-2 has-focus-visible:outline-ink", style === o.id ? "border-ink bg-raised" : "border-line-strong hover:bg-raised/60")}>
                <input type="radio" name="style" className="sr-only" checked={style === o.id} onChange={() => setStyle(o.id)} />
                <span className="block font-medium">{o.label}</span>
                <span className="block text-[13px] text-muted">{o.note}</span>
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset>
          <legend className="mb-2 font-semibold">What it may trade</legend>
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

        <ErrorNote>{error}</ErrorNote>
        <div className="flex justify-end gap-2">
          <Button look="quiet" onClick={onClose}>
            Cancel
          </Button>
          <Button look="primary" type="submit" busy={busy} disabled={!markets.length || (pair && !partner)}>
            Start with {money(Number(capital) || 0)}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
