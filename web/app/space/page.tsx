"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { RangeStrip, TimeChart } from "@/components/charts";
import { Rules } from "@/components/Rules";
import { STATUS, VENUES } from "@/components/SpaceTable";
import { askRename } from "@/components/RenameSpace";
import { useToast } from "@/components/ToastProvider";
import { Ago, Block, CopyNumber, Button, Dialog, ErrorNote, Facts, GradeMark, Loading, Menu, Page, PaneBar, Tabs, buttonClass, table } from "@/components/ui";
import { ApiError, del, post, type SpaceDetail } from "@/lib/api";
import { cn, held, moment, money, moneyChange, pctChange, price, quantity, tone, toneOfPct, veiled } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { ReviewPanel } from "@/components/space/ReviewPanel";
import { LimitBar } from "@/components/space/LimitBar";
import { GoLive } from "@/components/space/GoLive";
import { Holdings } from "@/components/space/Holdings";
import { useCurve } from "@/components/useCurve";

type View = "holdings" | "orders" | "trades" | "log" | "review";

function Waiting({ s }: { s: SpaceDetail }) {
  return (
    <ul>
            {s.orders.map((o) => (
              <li key={o.id} className="flex flex-wrap justify-between gap-x-6 border-b border-line px-6 py-2">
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
  );
}

/** Each trade shows the price when it was decided and the price it got. */
function Trades({ s }: { s: SpaceDetail }) {
  if (!s.fills.length) return <p className="px-6 py-4 text-soft">No trades yet.</p>;
  return (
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
                    <td className="text-right">{held(quantity(f.quantity))}</td>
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
  );
}

function Inspector({ s }: { s: SpaceDetail }) {
  return (
    <>
      <Block title="Loss limits">
        <div className="space-y-3">
          <LimitBar label={s.limits_own_trades ? "Its own trades, below their peak" : "Below its peak"} used={-s.drawdown} limit={s.limits.max_drawdown} />
          <LimitBar label={s.limits_own_trades ? "Its own trades, lost today" : "Lost today"} used={-s.limit_day} limit={s.limits.max_daily_loss} />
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
      </Block>
      <Block title="About">
        <Facts
          rows={[
            ["Started", <Ago key="started" at={s.created_at} />],
            ["With", money(s.capital)],
            ["Money", VENUES[s.venue]],
            ["Cash", money(s.cash)],
            ...(s.grade
              ? ([
                  [
                    "Evidence",
                    s.source_run_id ? (
                      <Link key="e" href={`/report?id=${s.source_run_id}`} className="hover:underline">
                        <GradeMark grade={s.grade} />
                      </Link>
                    ) : (
                      <GradeMark key="e" grade={s.grade} />
                    ),
                  ],
                ] as [string, React.ReactNode][])
              : []),
          ]}
        />
      </Block>
      <Block title="Rules">
        <Rules rules={s.rules} />
      </Block>
    </>
  );
}

function Inner() {
  const params = useSearchParams();
  const id = params.get("id");
  const router = useRouter();
  const toast = useToast();
  const { data: s, error, reload } = useApi<SpaceDetail>(id ? `/spaces/${id}` : null, 10_000);
  const [live, setLive] = useState(false);
  const [ask, setAsk] = useState<"" | "sell" | "remove">("");
  const [problem, setProblem] = useState("");
  const { points, cursor, then, ranges } = useCurve(s?.curve, "space");
  const [view, setView] = useState<View | "">("");

  async function act(path: string, body: unknown, done: string, back?: [path: string, body: unknown, done: string]) {
    setProblem("");
    try {
      await post(`/spaces/${id}/${path}`, body);
      toast("info", done, undefined, back && { action: { label: "Undo", run: () => void act(...back) } });
      await reload();
    } catch (e) {
      setProblem(e instanceof ApiError ? e.message : "That did not work");
    }
    setAsk("");
  }
  // Asked for from a menu elsewhere. The question still has to be answered here.
  const asking = params.get("ask") === "sell" && !!s && !s.mission_id && s.holdings.length > 0;
  useEffect(() => {
    if (!asking) return;
    setAsk("sell");
    router.replace(`/space?id=${id}`);
  }, [asking, id, router]);

  if (!s) return <Page title="Space" back={{ href: "/spaces", label: "Spaces" }}>{error || !id ? <ErrorNote retry={reload}>{error || "No space was chosen."}</ErrorNote> : <Loading shape="figure" />}</Page>;

  const change = s.equity - s.capital;
  const reviewed = s.status === "halted" || !!s.review;
  // A space that has stopped opens on the reason.
  const wanted = view || (s.status === "halted" ? "review" : "holdings");
  const tab = (wanted === "orders" && !s.orders.length) || (wanted === "review" && !reviewed) ? "holdings" : wanted;
  const worth = s.holdings.reduce((t, h) => t + h.value, 0);
  return (
    <Page
      title={s.name}
      back={{ href: "/spaces", label: "Spaces" }}
      name="space"
      fill
      views={points.length > 2 && ranges}
      actions={
        <>
          {s.mission_id && (
            <Link href={`/ai-space?id=${s.mission_id}`} className={buttonClass("plain", true)}>
              Open AI space
            </Link>
          )}
          {!s.mission_id && s.status === "running" && <Button small onClick={() => act("pause", {}, "Paused", s.venue === "broker_live" ? undefined : ["resume", {}, "Resumed"])}>Pause</Button>}
          {!s.mission_id && s.status === "paused" && s.venue !== "broker_live" && (
            <Button small look="primary" onClick={() => act("resume", {}, "Resumed")}>
              Resume
            </Button>
          )}
          <Menu
            label="More actions"
            items={[
              ...(!s.mission_id ? [{ label: "Rename…", onSelect: () => askRename({ id: s.id, name: s.name, ai: false }) }] : []),
              ...(s.venue !== "broker_live" ? [{ label: "Real money…", onSelect: () => setLive(true) }] : []),
              ...(!s.mission_id && s.holdings.length > 0 ? [{ label: "Sell everything…", destructive: true, onSelect: () => setAsk("sell") }] : []),
              ...(!s.mission_id && s.status !== "running" && !s.holdings.length ? [{ label: "Remove space…", destructive: true, onSelect: () => setAsk("remove") }] : []),
            ]}
          />
        </>
      }
      lower={
        <>
          <PaneBar>
            <Tabs
              label="Show"
              value={tab}
              onChange={setView}
              options={[
                { id: "holdings", label: "Holdings" },
                ...(s.orders.length ? [{ id: "orders" as const, label: `Waiting (${s.orders.length})` }] : []),
                { id: "trades", label: "Trades" },
                { id: "log", label: "Log" },
                ...(reviewed ? [{ id: "review" as const, label: "Review" }] : []),
              ]}
            />
          </PaneBar>
          <div className="@container min-h-0 flex-1 overflow-auto">
            {tab === "holdings" && <Holdings s={s} onTrades={() => setView("trades")} />}
            {tab === "orders" && <Waiting s={s} />}
            {tab === "trades" && <Trades s={s} />}
            {tab === "review" && <ReviewPanel space={s} onReview={() => act("review", {}, "Review started")} onRestart={(override) => act("resume", { override }, "Resumed")} />}
            {tab === "log" && (
              <ul>
                {s.events.map((e, i) => (
                  <li key={i} className="flex min-h-8 items-center gap-4 border-b border-line px-6 py-1">
                    <span className="w-24 shrink-0 text-muted">{moment(e.at)}</span>
                    <span className={e.kind === "halt" ? "text-down" : e.kind === "warning" ? "text-warn" : "text-soft"}>{veiled(e.text)}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </>
      }
      inspector={<Inspector s={s} />}
      inspectorLabel="Limits and rules"
    >
      <ErrorNote>{problem}</ErrorNote>
      <div className="shrink-0">
        <p className="type-wide text-figure font-medium"><CopyNumber value={then ? then.equity : s.equity}>{money(then ? then.equity : s.equity)}</CopyNumber></p>
        <p className="mt-1 flex flex-wrap gap-x-5 text-soft">
          {then ? (
            <>
              <span>{moment(then.at)}</span>
              <span>
                Holding {s.benchmark} {money(then.benchmark)}
              </span>
            </>
          ) : (
            <>
              <span className={STATUS[s.status].cls}>{STATUS[s.status].label}</span>
              <span className={toneOfPct(s.day_return)}>{pctChange(s.day_return, 2)} today</span>
              <span className={tone(change)}>
                {moneyChange(change)} ({pctChange(s.total_return, 2)}) since start
              </span>
            </>
          )}
        </p>
      </div>
      <div className="mt-4 flex min-h-40 flex-1 flex-col">
        {points.length > 2 ? (
          <TimeChart
            title={`Value of ${s.name}`}
            height="fill"
            names
            cursor={cursor}
            times={points.map((p) => p.at)}
            format={(v) => money(v, 0)}
            timeLabel={moment}
            series={[
              { key: "e", label: "This space", color: "var(--strategy)", values: points.map((p) => p.equity) },
              { key: "b", label: `Holding ${s.benchmark}`, color: "var(--muted)", values: points.map((p) => p.benchmark) },
            ]}
          />
        ) : (
          <p className="text-soft">The value chart appears after the first few price updates.</p>
        )}
      </div>

      {live && <GoLive space={s} onClose={() => setLive(false)} />}
      {ask === "sell" && (
        <Dialog title={`Sell ${s.holdings.length} ${s.holdings.length === 1 ? "holding" : "holdings"} worth ${money(worth, 0)}?`} onClose={() => setAsk("")}>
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
