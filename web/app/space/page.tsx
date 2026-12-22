"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { RangeStrip, TimeChart } from "@/components/charts";
import { Rules } from "@/components/Rules";
import { STATUS, VENUES } from "@/components/SpaceTable";
import { useToast } from "@/components/ToastProvider";
import { Button, Dialog, ErrorNote, GradeMark, Loading, Menu, Page, Section, buttonClass, table } from "@/components/ui";
import { ApiError, del, post, type SpaceDetail } from "@/lib/api";
import { ago, cn, moment, money, moneyChange, pct, pctChange, price, quantity, tone } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { ReviewPanel } from "@/components/space/ReviewPanel";
import { LimitBar } from "@/components/space/LimitBar";
import { GoLive } from "@/components/space/GoLive";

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
  if (!s) return <Page title="Space">{error || !id ? <ErrorNote retry={reload}>{error || "No space was chosen."}</ErrorNote> : <Loading shape="figure" />}</Page>;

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
          <Menu
            label="More actions"
            items={[
              ...(s.venue !== "broker_live" ? [{ label: "Real money…", onSelect: () => setLive(true) }] : []),
              ...(!s.mission_id && s.holdings.length > 0 ? [{ label: "Sell everything…", destructive: true, onSelect: () => setAsk("sell") }] : []),
              ...(!s.mission_id && s.status !== "running" && !s.holdings.length ? [{ label: "Remove space…", destructive: true, onSelect: () => setAsk("remove") }] : []),
            ]}
          />
        </>
      }
    >
      <ErrorNote>{problem}</ErrorNote>
      <p className="type-wide text-figure font-medium">
        {money(s.equity)}
        <span className={cn("ml-3 text-section", tone(s.equity - s.capital))}>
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
              <p className="text-body text-soft">{s.tracking.in_range === null ? "Compared with the backtest" : s.tracking.summary}</p>
              {s.tracking.expected_low !== undefined && s.tracking.expected_high !== undefined ? (
                <RangeStrip
                  low={s.tracking.expected_low}
                  high={s.tracking.expected_high}
                  mid={(s.tracking.expected_low + s.tracking.expected_high) / 2}
                  now={s.tracking.actual}
                  format={(v) => pctChange(v)}
                />
              ) : (
                <p className="text-body text-muted">{s.tracking.summary}</p>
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
              <li key={i} className="flex justify-between gap-4 text-body">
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
            <Button look="destroy" onClick={() => act("liquidate", {}, "Selling everything")}>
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
              look="destroy"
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
