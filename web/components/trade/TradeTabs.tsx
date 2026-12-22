"use client";

import { useState } from "react";
import { Check, Eye, EyeOff, Trash2, TriangleAlert, X } from "lucide-react";
import { Button, Dialog, ErrorNote, Field, Tabs, inputClass, table } from "@/components/ui";
import { del, put, type Drawing, type FeedbackPoint, type HandAccount, type HandPosition } from "@/lib/api";
import { cn, moment, money, moneyChange, pct, pctChange, price, quantity, tone } from "@/lib/format";

type Tab = "positions" | "trades" | "feedback" | "drawings";
const ENDED = { you: "You sold", stop: "Stop", target: "Target" };

function ExitsDialog({ position, onClose, onSaved }: { position: HandPosition; onClose: () => void; onSaved: (a: HandAccount) => void }) {
  const [stop, setStop] = useState(position.stop ? String(position.stop) : "");
  const [target, setTarget] = useState(position.target ? String(position.target) : "");
  const [warning, setWarning] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function save(seen: string[]) {
    setBusy(true);
    setError("");
    const value = (t: string) => (t.trim() ? Number(t.replace(/[,$\s]/g, "")) : null);
    try {
      onSaved(await put<HandAccount>("/hand/exits", { symbol: position.symbol, stop: value(stop), target: value(target), seen }));
      onClose();
    } catch (e) {
      const status = (e as { status?: number }).status;
      const text = e instanceof Error ? e.message : "Could not save";
      if (status === 409 && !seen.length) setWarning(text);
      else setError(text);
      setBusy(false);
    }
  }
  return (
    <Dialog title={`Stop and target for ${position.symbol}`} onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          void save([]);
        }}
      >
        <p className="text-soft">
          You bought at {price(position.average_price)} and it is now {price(position.price)}. Leave a field empty to have none.
        </p>
        <div className="grid grid-cols-2 gap-4">
          <Field label="Stop">
            <input
              inputMode="decimal"
              className={inputClass}
              value={stop}
              onChange={(e) => {
                setStop(e.target.value);
                setWarning("");
              }}
            />
          </Field>
          <Field label="Target">
            <input
              inputMode="decimal"
              className={inputClass}
              value={target}
              onChange={(e) => {
                setTarget(e.target.value);
                setWarning("");
              }}
            />
          </Field>
        </div>
        <ErrorNote>{error}</ErrorNote>
        {warning ? (
          <div className="border-l-2 border-down pl-3" role="alert">
            <p>{warning}</p>
            <div className="mt-3 flex gap-2">
              <Button look="primary" onClick={onClose}>
                Keep it as it is
              </Button>
              <Button look="danger" busy={busy} onClick={() => void save(["stop_removed", "stop_widened"])}>
                Change it anyway
              </Button>
            </div>
          </div>
        ) : (
          <Button type="submit" look="primary" busy={busy}>
            Save
          </Button>
        )}
      </form>
    </Dialog>
  );
}

function Points({ points }: { points: FeedbackPoint[] }) {
  return (
    <ul className="space-y-2.5">
      {points.map((p) => (
        <li key={p.id} className="flex gap-2.5">
          {p.tone === "good" ? <Check className="mt-0.5 size-4 shrink-0 text-up" aria-label="Good" /> : <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warn" aria-label="To work on" />}
          <span>
            <span className="font-medium">{p.title}.</span> <span className="text-soft">{p.text}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

export function TradeTabs({
  account,
  drawings,
  hidden,
  onHide,
  onDrawings,
  onAccount,
  onSell,
  onShow,
}: {
  account: HandAccount;
  drawings: Drawing[];
  hidden: boolean;
  onHide: (hidden: boolean) => void;
  onDrawings: () => void;
  onAccount: (a: HandAccount) => void;
  onSell: (p: HandPosition) => void;
  onShow: (symbol: string) => void;
}) {
  const [tab, setTab] = useState<Tab>("positions");
  const [editing, setEditing] = useState<HandPosition | null>(null);
  const [error, setError] = useState("");
  const { feedback } = account;
  const r = feedback.record;
  const act = async (work: () => Promise<unknown>) => {
    setError("");
    try {
      await work();
    } catch (e) {
      setError(e instanceof Error ? e.message : "That did not work");
    }
  };

  return (
    <section aria-label="Your account" className="flex h-64 shrink-0 flex-col border-t border-line">
      <div className="flex flex-wrap items-center gap-3 px-3 py-2">
        <Tabs
          label="Show"
          value={tab}
          onChange={setTab}
          options={[
            { id: "positions", label: `Positions${account.positions.length ? ` ${account.positions.length}` : ""}` },
            { id: "trades", label: "History" },
            { id: "feedback", label: "Feedback" },
            { id: "drawings", label: `Drawings${drawings.length ? ` ${drawings.length}` : ""}` },
          ]}
        />
        {tab === "drawings" && drawings.length > 0 && (
          <div className="ml-auto flex gap-1">
            <Button small look="quiet" aria-pressed={hidden} onClick={() => onHide(!hidden)}>
              {hidden ? <Eye className="size-4" aria-hidden /> : <EyeOff className="size-4" aria-hidden />}
              {hidden ? "Show on chart" : "Hide from chart"}
            </Button>
            <Button small look="quiet" onClick={() => void act(() => del(`/hand/drawings?symbol=${encodeURIComponent(drawings[0].symbol)}`).then(onDrawings))}>
              <Trash2 className="size-4" aria-hidden /> Remove all
            </Button>
          </div>
        )}
      </div>
      <div className="min-h-0 flex-1 overflow-auto">
        {error && (
          <div className="px-3 pb-2">
            <ErrorNote>{error}</ErrorNote>
          </div>
        )}

        {tab === "positions" && (
          <>
            {account.orders.map((o) => (
              <div key={o.id} className="flex items-center gap-3 border-b border-line px-4 py-2 text-[13.5px]" role="status">
                <span className="font-medium">
                  {o.side === "buy" ? "Buying" : "Selling"} {quantity(o.quantity)} {o.symbol}
                </span>
                <span className="text-muted">{o.note}</span>
                <Button small look="quiet" className="ml-auto" onClick={() => void act(() => del<HandAccount>(`/hand/orders/${o.id}`).then(onAccount))}>
                  Cancel
                </Button>
              </div>
            ))}
            {account.positions.length > 0 ? (
              <table className={table.root}>
                <thead className={table.head}>
                  <tr>
                    {["Symbol", "Held", "Bought at", "Now", "Result", "Of account", "Stop", "Target"].map((h) => (
                      <th key={h}>{h}</th>
                    ))}
                    <th>
                      <span className="sr-only">Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {account.positions.map((p) => (
                    <tr key={p.symbol} className={table.row}>
                      <td>
                        <button type="button" className="font-semibold hover:underline" onClick={() => onShow(p.symbol)}>
                          {p.symbol}
                        </button>
                      </td>
                      <td>{quantity(p.quantity)}</td>
                      <td>{price(p.average_price)}</td>
                      <td>{price(p.price)}</td>
                      <td className={tone(p.pnl)}>
                        {moneyChange(p.pnl)} ({pctChange(p.pnl_share)})
                      </td>
                      <td>{pct(p.share, 0)}</td>
                      <td className={p.stop ? "" : "text-warn"}>{p.stop ? price(p.stop) : "None"}</td>
                      <td>{p.target ? price(p.target) : "None"}</td>
                      <td className="text-right whitespace-nowrap">
                        <Button small look="quiet" onClick={() => setEditing(p)}>
                          Change exits
                        </Button>
                        <Button small look="quiet" onClick={() => onSell(p)}>
                          Sell
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              !account.orders.length && <p className="px-4 py-3 text-muted">Nothing held. Fill in the ticket to make a first trade.</p>
            )}
          </>
        )}

        {tab === "trades" &&
          (account.trades.length ? (
            <table className={table.root}>
              <thead className={table.head}>
                <tr>
                  {["Closed", "Symbol", "Amount", "Bought at", "Sold at", "Result", "Risked", "Ended by", "Warnings"].map((h) => (
                    <th key={h}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {account.trades.map((t) => (
                  <tr key={t.closed_at + t.symbol} className={table.row}>
                    <td className="whitespace-nowrap">{moment(t.closed_at)}</td>
                    <td className="font-semibold">{t.symbol}</td>
                    <td>{quantity(t.quantity)}</td>
                    <td>{price(t.entry)}</td>
                    <td>{price(t.exit)}</td>
                    <td className={tone(t.pnl)}>{moneyChange(t.pnl)}</td>
                    <td>{t.risked ? money(t.risked) : "No stop"}</td>
                    <td>{ENDED[t.ended_by]}</td>
                    <td>{t.warnings.length || "None"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="px-4 py-3 text-muted">Finished trades appear here, with costs counted.</p>
          ))}

        {tab === "feedback" && (
          <div className="space-y-4 px-4 py-2">
            {r && (
              <p>
                {r.wins} of {r.trades} trades made money. An average win is {money(r.average_win)} and an average loss {money(r.average_loss)}. In total{" "}
                <span className={tone(r.total)}>{moneyChange(r.total)}</span>.
              </p>
            )}
            {feedback.last.length > 0 && (
              <div>
                <h3 className="mb-1.5 text-[13px] font-medium text-muted">Your last trade</h3>
                <Points points={feedback.last} />
              </div>
            )}
            {feedback.habits.length > 0 && (
              <div>
                <h3 className="mb-1.5 text-[13px] font-medium text-muted">Habits</h3>
                <Points points={feedback.habits} />
              </div>
            )}
            <p className="text-[13px] text-muted">{feedback.note}.</p>
          </div>
        )}

        {tab === "drawings" &&
          (drawings.length ? (
            <ul>
              {drawings.map((d) => (
                <li key={d.id} className="flex items-start gap-3 border-b border-line px-4 py-2">
                  <div className="min-w-0 flex-1">
                    <p className="font-medium">
                      {d.shape.label && `${d.shape.label}. `}
                      {d.words}
                    </p>
                    <p className="text-[13.5px] text-soft">
                      {d.shape.why} <span className="text-muted">Drawn by {d.author === "Rules" ? "fixed rules" : d.author}.</span>
                    </p>
                  </div>
                  <Button small look="quiet" aria-label={`Remove: ${d.words}`} title="Remove" onClick={() => void act(() => del(`/hand/drawings/${d.id}`).then(onDrawings))}>
                    <X className="size-4" />
                  </Button>
                </li>
              ))}
            </ul>
          ) : (
            <p className={cn("px-4 py-3 text-muted")}>Ask for the important levels, a trend line or the risk of your order, and they are drawn and explained here.</p>
          ))}
      </div>
      {editing && <ExitsDialog position={editing} onClose={() => setEditing(null)} onSaved={onAccount} />}
    </section>
  );
}
