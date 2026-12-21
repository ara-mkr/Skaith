"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { RangeStrip, TimeChart } from "@/components/charts";
import { Rules } from "@/components/Rules";
import { STATUS, VENUES } from "@/components/SpaceTable";
import { useToast } from "@/components/ToastProvider";
import { Button, Dialog, ErrorNote, Field, GradeMark, Loading, Page, PassMark, Section, buttonClass, inputClass, table } from "@/components/ui";
import { ApiError, del, post, type LiveReadiness, type SpaceDetail } from "@/lib/api";
import { ago, cn, moment, money, moneyChange, pct, pctChange, price, quantity, tone } from "@/lib/format";
import { useApi } from "@/lib/hooks";

function LimitBar({ label, used, limit }: { label: string; used: number; limit: number }) {
  const share = Math.min(1, Math.max(0, used) / limit);
  return (
    <div>
      <div className="flex justify-between text-[13.5px]">
        <span className="text-soft">{label}</span>
        <span>
          {pct(Math.max(0, used))} <span className="text-muted">of {pct(limit, 0)}</span>
        </span>
      </div>
      <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-line" role="meter" aria-label={label} aria-valuenow={Math.round(share * 100)} aria-valuemin={0} aria-valuemax={100}>
        <div className={cn("h-full", share > 0.8 ? "bg-down" : share > 0.5 ? "bg-warn" : "bg-soft")} style={{ width: `${share * 100}%` }} />
      </div>
    </div>
  );
}

function ReviewPanel({ space, onRestart, onReview }: { space: SpaceDetail; onRestart: (override: boolean) => void; onReview: () => void }) {
  const r = space.review;
  if (!r)
    return (
      <div className="rounded-lg border border-down/50 p-5">
        <p className="type-wide font-semibold">Stopped itself. {space.status_reason}</p>
        <p className="working mt-1 text-soft">Working out what went wrong and testing possible fixes.</p>
        <Button small look="quiet" className="mt-3" onClick={onReview}>
          Run the review again
        </Button>
      </div>
    );
  const waiting = r.restart_after && Date.parse(r.restart_after) > Date.now();
  return (
    <div className="rounded-lg border border-line-strong bg-panel p-6">
      <p className="text-soft">Stopped itself. {space.status_reason}</p>
      <h2 className="type-wide mt-1 text-lg font-semibold">{r.headline}</h2>
      <p className="mt-1 max-w-[70ch] text-soft">{r.explanation}</p>
      <div className="mt-5 grid gap-8 md:grid-cols-2">
        <div>
          <h3 className="mb-2 font-semibold">What caused it</h3>
          <ul className="space-y-2">
            {r.causes.map((c) => (
              <li key={c.title}>
                {c.title}. <span className="text-soft">{c.detail}</span>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h3 className="mb-2 font-semibold">Mistakes and lesson</h3>
          <ul className="list-disc space-y-1 pl-4 text-soft">
            {r.mistakes.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
          <p className="mt-3 border-l-2 border-strategy pl-3">{r.lesson}</p>
          <p className="mt-2 text-[13px] text-muted">Figures come from recorded trades. Written by {r.written_by}.</p>
        </div>
      </div>
      <div className="mt-6 flex flex-wrap items-center gap-2 border-t border-line pt-4">
        {r.replacement_run_id && (
          <Link href={`/report?id=${r.replacement_run_id}`} className={buttonClass("primary")}>
            See the tested fix
          </Link>
        )}
        {r.decision === "restart" ? (
          <Button onClick={() => onRestart(false)} disabled={!!waiting}>
            {waiting ? `Can restart after ${moment(r.restart_after ?? "")}` : "Restart"}
          </Button>
        ) : (
          <Button look="danger" onClick={() => onRestart(true)}>
            Restart anyway
          </Button>
        )}
        {r.replacement_name && <span className="text-[13.5px] text-muted">{r.replacement_name}</span>}
      </div>
    </div>
  );
}

function GoLive({ space, onClose }: { space: SpaceDetail; onClose: () => void }) {
  const router = useRouter();
  const { data, error } = useApi<LiveReadiness>(`/spaces/${space.id}/live`);
  const [capital, setCapital] = useState("");
  const [phrase, setPhrase] = useState("");
  const [passcode, setPasscode] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState("");
  async function open() {
    setBusy(true);
    setFailed("");
    try {
      const made = await post<SpaceDetail>(`/spaces/${space.id}/live`, { capital: Number(capital), phrase, passcode });
      onClose();
      router.push(`/space?id=${made.id}`);
    } catch (e) {
      setFailed(e instanceof Error ? e.message : "Could not open the space");
      setBusy(false);
    }
  }
  return (
    <Dialog title="Trade this with real money" onClose={onClose}>
      <p className="text-soft">
        Orders go to your own Alpaca account. Your money stays at the broker, and this app cannot withdraw it. Every line below
        must pass first.
      </p>
      <ErrorNote>{error}</ErrorNote>
      {!data && !error && <Loading label="Checking" />}
      <ul className="mt-4 border-t border-line">
        {data?.checks.map((c) => (
          <li key={c.id} className="flex items-start gap-3 border-b border-line py-2">
            <span className="mt-0.5">
              <PassMark passed={c.passed} />
            </span>
            <span className="flex-1">{c.label}</span>
            <span className="max-w-[45%] text-right text-[13.5px] text-muted">{c.detail}</span>
          </li>
        ))}
      </ul>
      {data?.ready && (
        <form
          className="mt-5 space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            void open();
          }}
        >
          <p className="text-soft">You can lose this money. Past results, including these, do not guarantee anything.</p>
          <Field label="Starting money" hint={`At most ${money(data.max_capital)}, a tenth of your account, until it has 30 good days.`}>
            <input type="number" className={inputClass} min={1} max={data.max_capital} value={capital} required onChange={(e) => setCapital(e.target.value)} />
          </Field>
          <Field label={`Type: ${data.phrase}`}>
            <input className={inputClass} value={phrase} required onChange={(e) => setPhrase(e.target.value)} />
          </Field>
          <Field label="Passcode">
            <input type="password" autoComplete="off" className={inputClass} value={passcode} required onChange={(e) => setPasscode(e.target.value)} />
          </Field>
          <ErrorNote>{failed}</ErrorNote>
          <Button look="danger" type="submit" busy={busy} disabled={phrase !== data.phrase}>
            Start trading real money
          </Button>
        </form>
      )}
    </Dialog>
  );
}

function Inner() {
  const id = useSearchParams().get("id");
  const router = useRouter();
  const toast = useToast();
  const { data: s, error, reload } = useApi<SpaceDetail>(id ? `/spaces/${id}` : null, 10_000);
  const [live, setLive] = useState(false);
  const [ask, setAsk] = useState<"" | "sell" | "remove">("");
  const [problem, setProblem] = useState("");

  async function act(path: string, body: unknown, done: string) {
    setProblem("");
    try {
      await post(`/spaces/${id}/${path}`, body);
      toast("info", done);
      await reload();
    } catch (e) {
      setProblem(e instanceof ApiError ? e.message : "That did not work");
    }
    setAsk("");
  }
  if (!s) return <Page title="Space">{error || !id ? <ErrorNote retry={reload}>{error || "No space was chosen."}</ErrorNote> : <Loading />}</Page>;

  return (
    <Page
      title={s.name}
      actions={
        <>
          {s.mission_id && (
            <Link href={`/ai-space?id=${s.mission_id}`} className={buttonClass("primary")}>
              Open its AI space
            </Link>
          )}
          {!s.mission_id && s.status === "running" && <Button onClick={() => act("pause", {}, "Paused")}>Pause</Button>}
          {!s.mission_id && s.status === "paused" && s.venue !== "broker_live" && (
            <Button look="primary" onClick={() => act("resume", {}, "Trading again")}>
              Resume
            </Button>
          )}
          {!s.mission_id && s.holdings.length > 0 && <Button onClick={() => setAsk("sell")}>Sell everything</Button>}
          {!s.mission_id && s.status !== "running" && !s.holdings.length && (
            <Button look="danger" onClick={() => setAsk("remove")}>
              Remove
            </Button>
          )}
          {s.venue !== "broker_live" && <Button onClick={() => setLive(true)}>Real money</Button>}
        </>
      }
    >
      <ErrorNote>{problem}</ErrorNote>
      <p className="type-wide text-[28px] leading-tight font-semibold">
        {money(s.equity)}
        <span className={cn("ml-3 text-lg", tone(s.equity - s.capital))}>
          {moneyChange(s.equity - s.capital)} ({pctChange(s.total_return)})
        </span>
      </p>
      <p className="mt-1 mb-6 text-soft">
        <span className={STATUS[s.status].cls}>{STATUS[s.status].label}</span>. Started {ago(s.created_at)} with {money(s.capital)}.{" "}
        {VENUES[s.venue]}.{" "}
        {s.source_run_id && (
          <Link href={`/report?id=${s.source_run_id}`} className="underline decoration-line-strong underline-offset-4 hover:decoration-ink">
            Evidence
          </Link>
        )}{" "}
        {s.grade && <GradeMark grade={s.grade} className="ml-1" />}
      </p>

      {s.status === "halted" && (
        <ReviewPanel
          space={s}
          onReview={() => act("review", {}, "Review started")}
          onRestart={(override) => act("resume", { override }, "Trading again")}
        />
      )}

      <div className="mt-6 grid gap-8 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="rounded-lg border border-line bg-panel p-5">
          {s.curve.length > 2 ? (
            <TimeChart
              title={`Value of ${s.name}`}
              height={260}
              times={s.curve.map((p) => p.at)}
              format={(v) => money(v, 0)}
              timeLabel={moment}
              series={[
                { key: "e", label: s.name, color: "var(--strategy)", values: s.curve.map((p) => p.equity) },
                { key: "b", label: `Holding ${s.benchmark}`, color: "var(--muted)", values: s.curve.map((p) => p.benchmark) },
              ]}
            />
          ) : (
            <p className="text-soft">The value chart appears after the first few price updates.</p>
          )}
        </div>
        <div className="space-y-5">
          <LimitBar label="Below its peak" used={-s.drawdown} limit={s.limits.max_drawdown} />
          <LimitBar label="Lost today" used={-s.day_return} limit={s.limits.max_daily_loss} />
          {s.tracking && (
            <div>
              <p className="text-[13.5px] text-soft">{s.tracking.in_range === null ? "Compared with the backtest" : s.tracking.summary}</p>
              {s.tracking.expected_low !== undefined && s.tracking.expected_high !== undefined ? (
                <RangeStrip
                  low={s.tracking.expected_low}
                  high={s.tracking.expected_high}
                  mid={(s.tracking.expected_low + s.tracking.expected_high) / 2}
                  now={s.tracking.actual}
                  format={(v) => pctChange(v)}
                />
              ) : (
                <p className="text-[13.5px] text-muted">{s.tracking.summary}</p>
              )}
            </div>
          )}
        </div>
      </div>

      {s.orders.length > 0 && (
        <Section title="Orders waiting">
          <ul className="border-t border-line">
            {s.orders.map((o) => (
              <li key={o.id} className="flex flex-wrap justify-between gap-x-6 border-b border-line py-2.5">
                <span>
                  <b className="font-semibold">
                    {o.side === "buy" ? "Buy" : "Sell"} {o.symbol}
                  </b>
                  , about {money(o.quantity * o.decision_price)}. <span className="text-soft">{o.reason.charAt(0).toUpperCase() + o.reason.slice(1)}</span>
                </span>
                <span className="text-muted">{o.note}</span>
              </li>
            ))}
          </ul>
        </Section>
      )}

      <Section title="Holdings">
        {s.holdings.length ? (
          <div className={table.wrap}>
            <table className={table.root}>
              <thead className={table.head}>
                <tr>
                  <th>Symbol</th>
                  <th className="text-right">Amount</th>
                  <th className="text-right">Paid</th>
                  <th className="text-right">Now</th>
                  <th className="text-right">Value</th>
                  <th className="text-right">Share</th>
                  <th className="text-right">Gain</th>
                </tr>
              </thead>
              <tbody>
                {s.holdings.map((h) => (
                  <tr key={h.symbol} className={table.row}>
                    <td className="font-semibold">
                      <Link href={`/chart?symbol=${encodeURIComponent(h.symbol)}`} className="hover:underline">
                        {h.symbol}
                      </Link>
                    </td>
                    <td className="text-right">{quantity(h.quantity)}</td>
                    <td className="text-right">{price(h.average_price)}</td>
                    <td className="text-right">{price(h.price)}</td>
                    <td className="text-right">{money(h.value)}</td>
                    <td className="text-right text-soft">{pct(h.weight, 0)}</td>
                    <td className={cn("text-right font-semibold", tone(h.pnl))}>{moneyChange(h.pnl)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-soft">All {money(s.cash)} is in cash.</p>
        )}
      </Section>

      <div className="grid gap-x-12 lg:grid-cols-2">
        <Section title="How it trades">
          <Rules rules={s.rules} />
        </Section>
        <Section title="Log">
          <ul className="max-h-80 space-y-2 overflow-y-auto pr-2">
            {s.events.map((e, i) => (
              <li key={i} className="flex justify-between gap-4 text-[13.5px]">
                <span className={e.kind === "halt" ? "text-down" : e.kind === "warning" ? "text-warn" : "text-soft"}>{e.text}</span>
                <span className="shrink-0 text-muted">{moment(e.at)}</span>
              </li>
            ))}
          </ul>
        </Section>
      </div>

      {s.fills.length > 0 && (
        <Section title="Trades made" note="Each shows the price when it was decided and the price it got.">
          <div className={table.wrap}>
            <table className={table.root}>
              <thead className={table.head}>
                <tr>
                  <th>When</th>
                  <th>Trade</th>
                  <th className="text-right">Amount</th>
                  <th className="text-right">Decided at</th>
                  <th className="text-right">Got</th>
                  <th className="text-right">Cost</th>
                  <th className="text-right">Result</th>
                  <th>Why</th>
                </tr>
              </thead>
              <tbody>
                {s.fills.slice(0, 60).map((f) => (
                  <tr key={f.id} className={table.row}>
                    <td className="whitespace-nowrap text-muted">{moment(f.filled_at)}</td>
                    <td className="font-semibold">
                      {f.side === "buy" ? "Bought" : "Sold"} {f.symbol}
                    </td>
                    <td className="text-right">{quantity(f.quantity)}</td>
                    <td className="text-right text-soft">{price(f.decision_price)}</td>
                    <td className="text-right">{price(f.price)}</td>
                    <td className="text-right text-soft">{money(f.cost, 2)}</td>
                    <td className={cn("text-right font-semibold", f.realized_pnl !== null && tone(f.realized_pnl))}>
                      {f.realized_pnl === null ? "" : moneyChange(f.realized_pnl)}
                    </td>
                    <td className="max-w-72 truncate text-soft" title={f.reason}>
                      {f.reason}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      )}

      {live && <GoLive space={s} onClose={() => setLive(false)} />}
      {ask === "sell" && (
        <Dialog title="Sell everything in this space?" onClose={() => setAsk("")}>
          <p className="text-soft">Sells {s.holdings.map((h) => h.symbol).join(", ")} at the next available price and pauses the space.</p>
          <div className="mt-5 flex justify-end gap-2">
            <Button look="quiet" onClick={() => setAsk("")}>
              Keep holdings
            </Button>
            <Button look="danger" onClick={() => act("liquidate", {}, "Selling everything")}>
              Sell everything
            </Button>
          </div>
        </Dialog>
      )}
      {ask === "remove" && (
        <Dialog title="Remove this space?" onClose={() => setAsk("")}>
          <p className="text-soft">It disappears from the desk. Its records stay on this computer.</p>
          <div className="mt-5 flex justify-end gap-2">
            <Button look="quiet" onClick={() => setAsk("")}>
              Keep
            </Button>
            <Button
              look="danger"
              onClick={() =>
                del(`/spaces/${s.id}`)
                  .then(() => router.push("/spaces"))
                  .catch((e: Error) => {
                    setProblem(e.message);
                    setAsk("");
                  })
              }
            >
              Remove space
            </Button>
          </div>
        </Dialog>
      )}
    </Page>
  );
}

export default function SpacePage() {
  return (
    <Suspense fallback={<Loading />}>
      <Inner />
    </Suspense>
  );
}
