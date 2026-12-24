"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, Crosshair, OctagonAlert } from "lucide-react";
import { Button, Dialog, ErrorNote, Tabs, inputBase } from "@/components/ui";
import { post, type HandAccount, type Preview, type Ticket, type TradeWarning } from "@/lib/api";
import { cn, dollars as money, money as balance, pct, price as fmtPrice, quantity as fmtQuantity } from "@/lib/format";

/** The ticket as typed. Text, so that a half-written number is never changed under the cursor. */
export interface Draft {
  side: "buy" | "sell";
  unit: "money" | "units";
  amount: string;
  stop: string;
  target: string;
  filledBy: string;
}
export const EMPTY: Draft = { side: "buy", unit: "money", amount: "", stop: "", target: "", filledBy: "" };

const number = (text: string): number | null => {
  const n = Number(text.replace(/[,$\s]/g, ""));
  return text.trim() && Number.isFinite(n) && n > 0 ? n : null;
};

export function toTicket(draft: Draft, symbol: string, price: number | null): Ticket | null {
  const amount = number(draft.amount);
  if (!amount || !price) return null;
  const buying = draft.side === "buy";
  return {
    symbol,
    side: draft.side,
    quantity: Number((draft.unit === "money" ? amount / price : amount).toPrecision(9)),
    stop: buying ? number(draft.stop) : null,
    target: buying ? number(draft.target) : null,
  };
}

export function WarningList({ warnings }: { warnings: TradeWarning[] }) {
  return (
    <ul className="space-y-3">
      {warnings.map((w) => {
        const Icon = w.level === "high" ? OctagonAlert : AlertTriangle;
        return (
          <li key={w.id} className="flex gap-2.5">
            <Icon className={cn("mt-0.5 size-4 shrink-0", w.level === "high" ? "text-down" : "text-warn")} aria-label={w.level === "high" ? "Serious warning" : "Warning"} />
            <div>
              <p className="font-medium">{w.title}</p>
              <p className="text-body text-soft">{w.text}</p>
            </div>
          </li>
        );
      })}
    </ul>
  );
}

export function TicketForm({
  symbol,
  price,
  marketOpen,
  account,
  draft,
  onChange,
  picking,
  onPick,
  onSent,
  coachName,
  onAsk,
}: {
  symbol: string;
  price: number | null;
  marketOpen: boolean;
  account: HandAccount;
  draft: Draft;
  onChange: (patch: Partial<Draft>) => void;
  picking: "stop" | "target" | null;
  onPick: (what: "stop" | "target" | null) => void;
  onSent: (account: HandAccount) => void;
  coachName: string;
  onAsk: (question: string) => void;
}) {
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState<Preview | null>(null);
  const held = account.positions.find((p) => p.symbol === symbol);
  const ticket = useMemo(() => toTicket(draft, symbol, price), [draft, symbol, price]);
  const key = JSON.stringify(ticket);

  useEffect(() => {
    if (key === "null") return setPreview(null);
    let live = true;
    const timer = setTimeout(() => {
      post<Preview>("/hand/preview", JSON.parse(key))
        .then((p) => {
          if (!live) return;
          setPreview(p);
          setError("");
        })
        .catch((e: Error) => live && setError(e.message));
    }, 300);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [key]);

  const send = useCallback(
    async (order: Ticket, seen: string[]) => {
      setBusy(true);
      setError("");
      try {
        onSent(await post<HandAccount>("/hand/orders", { ticket: order, seen }));
        setConfirm(null);
        onChange(EMPTY);
      } catch (e) {
        setConfirm(null);
        setError(e instanceof Error ? e.message : "The order was not sent");
      } finally {
        setBusy(false);
      }
    },
    [onSent, onChange],
  );

  /** Look once more at the moment of the click, so that what is confirmed is what is sent. */
  async function review() {
    if (!ticket) return;
    setBusy(true);
    setError("");
    try {
      const now = await post<Preview>("/hand/preview", ticket);
      setPreview(now);
      if (now.problems.length) setError(now.problems[0]);
      else if (now.warnings.length) setConfirm(now);
      else return await send(now.ticket, []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "The order could not be checked");
    }
    setBusy(false);
  }

  const shown = ticket ? preview : null;
  const unit = symbol.includes("/") ? symbol.split("/")[0] : "shares";
  const buying = draft.side === "buy";
  const verb = buying ? "Buy" : "Sell";

  const exit = (what: "stop" | "target", label: string, hint: string) => (
    <div>
      <label htmlFor={`ticket-${what}`} className="mb-1 block text-body font-medium text-soft">
        {label}
      </label>
      <div className="relative">
        <input
          id={`ticket-${what}`}
          inputMode="decimal"
          autoComplete="off"
          placeholder={hint}
          value={draft[what]}
          onChange={(e) => onChange({ [what]: e.target.value })}
          className={cn(inputBase, "w-full pr-9")}
        />
        <button
          type="button"
          aria-pressed={picking === what}
          title={`Pick the ${what} on the chart`}
          aria-label={`Pick the ${what} on the chart`}
          onClick={() => onPick(picking === what ? null : what)}
          className={cn("absolute top-1 right-1 rounded p-1.5 hover:text-ink", picking === what ? "bg-raised text-ink" : "text-muted")}
        >
          <Crosshair className="size-4" />
        </button>
      </div>
    </div>
  );

  return (
    <form
      aria-label="Order ticket"
      className="space-y-3 p-4"
      onSubmit={(e) => {
        e.preventDefault();
        void review();
      }}
    >
      <div className="flex items-center justify-between gap-3">
        <Tabs
          label="Buy or sell"
          value={draft.side}
          onChange={(side) => onChange({ side })}
          options={[
            { id: "buy", label: "Buy" },
            { id: "sell", label: "Sell" },
          ]}
        />
        <span className="text-right">
          <span className="block text-section font-semibold">{price ? fmtPrice(price) : "No price"}</span>
          {!marketOpen && <span className="block text-meta text-muted">Market closed</span>}
        </span>
      </div>

      <div>
        <div className="mb-1 flex items-baseline justify-between">
          <label htmlFor="ticket-amount" className="text-body font-medium text-soft">
            Amount
          </label>
          <button type="button" onClick={() => onChange({ unit: draft.unit === "money" ? "units" : "money", amount: "" })} className="text-body text-muted underline underline-offset-2 hover:text-ink">
            {draft.unit === "money" ? `Use ${unit}` : "Use dollars"}
          </button>
        </div>
        <input
          id="ticket-amount"
          inputMode="decimal"
          autoComplete="off"
          placeholder={draft.unit === "money" ? "$ to spend" : `Number of ${unit}`}
          value={draft.amount}
          onChange={(e) => onChange({ amount: e.target.value })}
          className={cn(inputBase, "w-full")}
        />
        <p className="mt-1 text-meta text-muted">
          {buying ? (
            `${balance(account.cash)} in cash`
          ) : held ? (
            <>
              You hold {fmtQuantity(held.quantity)}.{" "}
              <button type="button" className="underline underline-offset-2 hover:text-ink" onClick={() => onChange({ unit: "units", amount: String(held.quantity) })}>
                Sell all
              </button>
            </>
          ) : (
            `You hold no ${symbol}`
          )}
        </p>
      </div>

      {buying && (
        <div className="grid grid-cols-2 gap-3">
          {exit("stop", "Stop", held?.stop ? fmtPrice(held.stop) : "Sell below")}
          {exit("target", "Target", held?.target ? fmtPrice(held.target) : "Sell above")}
        </div>
      )}

      {shown && !shown.problems.length && (
        <dl className="grid grid-cols-[1fr_auto] gap-y-1 border-t border-line pt-3 text-body">
          <dt className="text-muted">{buying ? "You spend" : "You get"}</dt>
          <dd className="text-right">
            {money(shown.value)} <span className="text-muted">({fmtQuantity(shown.ticket.quantity)})</span>
          </dd>
          <dt className="text-muted">Costs, about</dt>
          <dd className="text-right">{money(shown.cost)}</dd>
          {buying && (
            <>
              <dt className="text-muted">Of your account</dt>
              <dd className="text-right">{pct(shown.account_share)}</dd>
            </>
          )}
          {shown.loss_at_stop !== null && (
            <>
              <dt className="text-muted">If the stop is hit</dt>
              <dd className="text-right text-down">{money(-shown.loss_at_stop)}</dd>
            </>
          )}
          {shown.gain_at_target !== null && (
            <>
              <dt className="text-muted">If the target is hit</dt>
              <dd className="text-right text-up">+{money(shown.gain_at_target)}</dd>
            </>
          )}
        </dl>
      )}
      {buying && shown?.size_for_small_risk && (
        <button
          type="button"
          className="text-left text-body text-muted underline underline-offset-2 hover:text-ink"
          onClick={() => onChange({ unit: "units", amount: String(Number(shown.size_for_small_risk!.toPrecision(5))) })}
        >
          Size it to lose at most 1% of the account at that stop
        </button>
      )}

      {shown && shown.warnings.length > 0 && (
        <div role="status" className="rounded-md border border-warn/40 bg-warn/8 px-3 py-2.5">
          <p className="mb-1 text-body font-medium text-warn">{shown.warnings.length === 1 ? "One warning" : `${shown.warnings.length} warnings`}</p>
          <ul className="space-y-0.5 text-body">
            {shown.warnings.map((w) => (
              <li key={w.id} className="flex items-center gap-2">
                <span aria-hidden className={cn("size-1.5 shrink-0 rounded-full", w.level === "high" ? "bg-down" : "bg-warn")} />
                {w.title}
              </li>
            ))}
          </ul>
        </div>
      )}
      {shown && shown.problems.length > 0 && <p className="text-body text-down">{shown.problems.join(". ")}</p>}
      <ErrorNote>{error}</ErrorNote>
      {draft.filledBy && (
        <p className="border-l-2 border-strategy pl-3 text-body text-soft">{draft.filledBy} filled this in. Nothing is sent until you press the button.</p>
      )}
      <Button type="submit" look="primary" className="w-full" busy={busy} disabled={!ticket || !!shown?.problems.length || (buying && account.halted)} why={buying && account.halted ? "Trading is stopped" : shown?.problems.length ? shown.problems.join(". ") : "Fill in the ticket first"}>
        {verb} {symbol}
      </Button>
      {buying && account.halted && <p className="text-body text-down">Trading is stopped, so nothing can be bought.</p>}
      {buying && (
        <p className="text-meta text-muted">
          Practice money. Stops are checked every few seconds while the app is open, so one can sell late and for less than you set.
        </p>
      )}

      {confirm && (
        <Dialog title="Before you buy" onClose={() => setConfirm(null)}>
          <WarningList warnings={confirm.warnings} />
          <div className="mt-6 flex flex-wrap justify-end gap-2">
            <Button
              look="quiet"
              onClick={() => {
                setConfirm(null);
                onAsk("Explain the warnings on this order in plain words. What could go wrong?");
              }}
            >
              Ask {coachName} about this
            </Button>
            <Button look="danger" busy={busy} onClick={() => void send(confirm.ticket, confirm.warnings.map((w) => w.id))}>
              Buy anyway
            </Button>
            <Button look="primary" autoFocus onClick={() => setConfirm(null)}>
              Go back
            </Button>
          </div>
        </Dialog>
      )}
    </form>
  );
}
