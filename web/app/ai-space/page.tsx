"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useMemo, useState } from "react";
import { FanChart, TimeChart } from "@/components/charts";
import { IdeaViews } from "@/components/IdeaViews";
import { MARKET_NAMES, statusOf, teamName } from "@/components/ai-spaces";
import { LifeLine } from "@/components/LifeLine";
import { ModelPicker } from "@/components/TeamPicker";
import { Rules } from "@/components/Rules";
import { useToast } from "@/components/ToastProvider";
import { Block, Button, Dialog, ErrorNote, Facts, Field, GradeMark, Loading, Menu, Page, PassMark, Section, Select, Tabs, inputClass, table } from "@/components/ui";
import { ApiError, api, del, post, put, type AiSpace, type AppSettings, type Cycle, type Idea, type ModelRef } from "@/lib/api";
import { ago, cn, moment, money, moneyChange, pct, pctChange, ratio, tone } from "@/lib/format";
import { useApi } from "@/lib/hooks";

const TRIGGERS: Record<Cycle["trigger"], string> = {
  start: "First round",
  schedule: "Weekly round",
  stop: "After a strategy was stopped",
  asked: "Asked by you",
};
const isModel = (author: string) => author !== "generator" && author !== "textbook";
const authorName = (a: string) => (a === "generator" ? "Generated" : a === "textbook" ? "Textbook" : a);

function odds(p: number): string {
  if (p < 0.001) return "under 1 in 1,000";
  if (p > 0.995) return "almost certain";
  return p >= 0.095 ? pct(p, 0) : `1 in ${Math.round(1 / p).toLocaleString("en-US")}`;
}

function IdeaDialog({ idea, onClose }: { idea: Idea; onClose: () => void }) {
  const [view, setView] = useState<"rules" | "code">("rules");
  return (
    <Dialog title={idea.name} onClose={onClose} wide>
      <p className="mb-4 text-soft">
        {isModel(idea.author) ? `Written by ${idea.author}` : authorName(idea.author)} for {MARKET_NAMES[idea.market].toLowerCase()}.
        {idea.cagr !== null && idea.max_drawdown !== null && idea.sharpe !== null && (
          <>
            {" "}
            On the earlier data it made {pct(idea.cagr)} a year with a worst fall of {pct(Math.abs(idea.max_drawdown), 0)} and a Sharpe of{" "}
            {ratio(idea.sharpe)}.
          </>
        )}
      </p>
      {idea.problem && <ErrorNote>Refused: {idea.problem}</ErrorNote>}
      {idea.code ? (
        <>
          <Tabs value={view} label="Show" onChange={setView} options={[{ id: "rules", label: "In words" }, { id: "code", label: "Code" }]} />
          <div className="mt-4">
            {view === "rules" ? (
              <Rules rules={idea.rules} />
            ) : (
              <>
                <pre className="max-h-96 overflow-auto rounded-md border border-line bg-ground p-4 font-mono text-meta leading-relaxed text-soft">{JSON.stringify(idea.code, null, 2)}</pre>
                <p className="mt-2 text-body text-muted">This is exactly what the backtest and the live desk run.</p>
              </>
            )}
          </div>
        </>
      ) : (
        !idea.problem && <p className="text-muted">A generated or published idea. The market&apos;s winner has a full report.</p>
      )}
    </Dialog>
  );
}

function Contest({ cycle, live }: { cycle: Cycle; live: boolean }) {
  const [open, setOpen] = useState<Idea | null>(null);
  const [all, setAll] = useState(false);
  const drawn = useMemo(
    () =>
      cycle.ideas.flatMap((i, k) =>
        i.status !== "tested" || i.cagr === null || i.max_drawdown === null || i.sharpe === null
          ? []
          : [
              {
                key: String(k),
                name: i.name,
                from: isModel(i.author) ? ("model" as const) : i.author === "textbook" ? ("textbook" as const) : ("generated" as const),
                market: MARKET_NAMES[i.market],
                growth: i.cagr,
                fall: Math.abs(i.max_drawdown),
                sharpe: i.sharpe,
                winner: i.winner,
              },
            ],
      ),
    [cycle.ideas],
  );
  const rank = (i: Idea) => (i.status === "tested" ? (i.score ?? -9) : i.status === "waiting" ? 99 : -99);
  const rows = [...cycle.ideas].sort((a, b) => Number(b.winner) - Number(a.winner) || rank(b) - rank(a));
  const mine = rows.filter((i) => isModel(i.author) || i.winner);
  const shown = all || !mine.length ? rows : mine;
  const decided = new Set(cycle.markets.map((r) => r.market));
  if (!cycle.ideas.length) return null;
  return (
    <div className="space-y-5">
      {drawn.length > 1 && (
        <div>
          <IdeaViews ideas={drawn} onOpen={(key) => setOpen(cycle.ideas[Number(key)])} />
        </div>
      )}
      <div className={cn(table.wrap, "max-h-[26rem] overflow-y-auto")}>
        <table className={table.root}>
          <thead className={cn(table.head, "sticky top-0 bg-ground")}>
            <tr>
              <th>Strategy</th>
              <th>Written by</th>
              <th>Market</th>
              <th className="text-right">Growth a year</th>
              <th className="text-right">Worst fall</th>
              <th className="text-right">Sharpe</th>
              <th>Result</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((i, k) => (
              <tr key={`${i.fingerprint}${k}`} className={table.row}>
                <td className="max-w-80 truncate">
                  <button type="button" className="text-left font-medium hover:underline" onClick={() => setOpen(i)}>
                    {i.name}
                  </button>
                </td>
                <td className={cn("max-w-44 truncate", isModel(i.author) ? "text-ink" : "text-muted")}>{authorName(i.author)}</td>
                <td className="whitespace-nowrap text-soft">{i.status === "rejected" ? "" : MARKET_NAMES[i.market]}</td>
                <td className={cn("text-right", i.cagr !== null && tone(i.cagr))}>{i.cagr === null ? "" : pct(i.cagr)}</td>
                <td className="text-right text-soft">{i.max_drawdown === null ? "" : pct(Math.abs(i.max_drawdown), 0)}</td>
                <td className="text-right font-semibold">{i.sharpe === null ? "" : ratio(i.sharpe)}</td>
                <td className="whitespace-nowrap">
                  {i.winner ? (
                    <span className="font-medium text-ink">Selected</span>
                  ) : i.status === "rejected" ? (
                    <span className="text-warn">Not valid</span>
                  ) : i.status === "waiting" ? (
                    <span className="text-muted">{live ? "Waiting to be tested" : "Not tested"}</span>
                  ) : (
                    <span className="text-muted">{decided.has(i.market) ? "Not selected" : "Tested"}</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {mine.length > 0 && mine.length < rows.length && (
        <Button small look="quiet" onClick={() => setAll(!all)}>
          {all ? "Show only its own ideas and those selected" : `Show all ${rows.length} ideas`}
        </Button>
      )}
      {open && <IdeaDialog idea={open} onClose={() => setOpen(null)} />}
    </div>
  );
}

function Verdicts({ cycle }: { cycle: Cycle }) {
  if (!cycle.markets.length) return null;
  return (
    <ul className="border-t border-line">
      {cycle.markets.map((r) => {
        const veto = cycle.vetoed.find((v) => v.name === r.winner);
        return (
          <li key={r.market} className="grid gap-x-6 gap-y-1 border-b border-line py-3 md:grid-cols-[13rem_1fr_auto]">
            <span className="flex items-center gap-2 self-start">
              <PassMark passed={r.passed && !veto} critical={!r.passed} />
              {MARKET_NAMES[r.market]}
            </span>
            <span>
              <span className="font-medium">{r.winner || "No winner"}</span>{" "}
              {r.winner && <span className="text-muted">{isModel(r.author) ? `by ${r.author}` : authorName(r.author).toLowerCase()}, best of {r.tried}</span>}
              <span className="block text-body text-soft">{veto ? `Vetoed by ${veto.by}. ${veto.reason}` : r.reason}</span>
              {r.beaten && <span className="block text-body text-muted">First place went to {r.beaten}, which failed its checks. This runner-up passed them.</span>}
              {r.rehearsal_growth !== null && (
                <span className="block text-body text-muted">
                  Picking a winner every quarter without hindsight would have made {pct(r.rehearsal_growth)} a year, against {pct(r.rehearsal_benchmark ?? 0)} for just holding.
                </span>
              )}
            </span>
            {r.run_id && (
              <span className="flex items-center gap-4 self-start text-body">
                <GradeMark grade={r.grade} />
                <Link href={`/report?id=${r.run_id}`} className="underline decoration-line-strong underline-offset-4 hover:decoration-ink">
                  Report
                </Link>
              </span>
            )}
          </li>
        );
      })}
    </ul>
  );
}

function Round({ cycle, live = false }: { cycle: Cycle; live?: boolean }) {
  return (
    <div className="space-y-6">
      {cycle.decision && (
        <p className="max-w-[72ch]">
          {cycle.decision} <span className="text-body text-muted">Decided by {cycle.decided_by}.</span>
        </p>
      )}
      {cycle.views.length > 0 && (
        <div className={cn("grid gap-4", cycle.views.length > 1 && "md:grid-cols-2")}>
          {cycle.views.map((v) => (
            <blockquote key={v.author}>
              <p className="text-soft">{v.text}</p>
              <footer className="mt-2 text-body text-muted">{v.author}, before testing</footer>
            </blockquote>
          ))}
        </div>
      )}
      <Verdicts cycle={cycle} />
      <Contest cycle={cycle} live={live} />
      {cycle.notes.length > 0 && (
        <ul className="space-y-1 text-body text-muted">
          {cycle.notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

function OddsPanel({ cycle, space }: { cycle: Cycle; space: AiSpace }) {
  const o = cycle.odds;
  if (!o) return null;
  const facts = [
    { label: "Reaches its floor within a year", value: odds(o.shut_down) },
    { label: "Ends the year with a loss", value: odds(o.lose_money) },
    { label: "Doubles at some point", value: odds(o.double) },
    { label: "Median outcome", value: pctChange(o.middle - 1) },
  ];
  return (
    <Section
      title="Simulated outcomes over one year"
      note={`4,000 possible years, built by reshuffling ${o.years_of_data} years of what these strategies would have earned. Half of the average gain is taken off, because history flatters. This is not a forecast.`}
    >
      <dl className="mb-4 flex flex-wrap gap-x-10 gap-y-3">
        {facts.map((f) => (
          <div key={f.label}>
            <dt className="text-body text-muted">{f.label}</dt>
            <dd className="type-wide mt-1 text-section font-semibold">{f.value}</dd>
          </div>
        ))}
      </dl>
      <div>
        <FanChart fan={o.fan} start={space.value} floor={space.floor_value} format={(v) => money(v, v >= 1000 ? 0 : 2)} />
      </div>
    </Section>
  );
}

function TeamDialog({ space, onClose, onDone }: { space: AiSpace; onClose: () => void; onDone: () => void }) {
  const { data } = useApi<AppSettings>("/settings");
  const [lead, setLead] = useState<ModelRef | null>(space.team_choice.lead);
  const [partner, setPartner] = useState<ModelRef | null>(space.team_choice.partner);
  const [error, setError] = useState("");
  return (
    <Dialog title="Change models" onClose={onClose}>
      {!data ? (
        <Loading />
      ) : (
        <div className="space-y-4">
          <ModelPicker label="Lead model" ai={data.ai} value={lead} empty="Same as the app" onChange={setLead} />
          <ModelPicker label="Second model" ai={data.ai} value={partner} empty="None" onChange={setPartner} />
          <ErrorNote>{error}</ErrorNote>
          <div className="flex justify-end gap-2">
            <Button look="quiet" onClick={onClose}>
              Cancel
            </Button>
            <Button
              look="primary"
              onClick={() =>
                put(`/missions/${space.id}/team`, { lead, partner })
                  .then(() => {
                    onDone();
                    onClose();
                  })
                  .catch((e: Error) => setError(e.message))
              }
            >
              Use from the next round
            </Button>
          </div>
        </div>
      )}
    </Dialog>
  );
}

function Inspector({ s }: { s: AiSpace }) {
  return (
    <>
      <Block title="About">
        <Facts
          rows={[
            ["Models", teamName(s.team)],
            ["Started", ago(s.created_at)],
            ["With", money(s.capital)],
            ["Closes at", money(s.floor_value)],
            ["Money", s.venue === "broker_live" ? "Real, at your broker" : s.venue === "broker_paper" ? "Paper, at your broker" : "Simulated"],
            ["Holding SPY instead", pctChange(s.benchmark_return, 2)],
            ...(s.ai_cost > 0
              ? ([
                  ["AI cost to date", money(s.ai_cost, 2)],
                  ["Result after AI cost", moneyChange(s.value - s.capital - s.ai_cost, 2)],
                ] as [string, string][])
              : []),
          ]}
        />
        <p className="mt-2 text-muted">No model or backtest can promise a profit.</p>
      </Block>
      <Block title="Log">
        <ul className="space-y-2">
          {s.events.map((e, i) => (
            <li key={i} className={e.kind === "end" ? "text-down" : e.kind === "warning" ? "text-warn" : e.kind === "good" ? "text-up" : "text-soft"}>
              <span className="block text-meta text-muted">{moment(e.at)}</span>
              {e.text}
            </li>
          ))}
        </ul>
      </Block>
      {s.retired.length > 0 && (
        <Block title="Retired strategies">
          <ul className="space-y-2">
            {s.retired.map((r, i) => (
              <li key={i}>
                <span className="flex justify-between gap-3">
                  <span className="font-semibold">{r.name}</span>
                  <span className={cn("shrink-0", tone(r.came_out - r.put_in))}>{moneyChange(r.came_out - r.put_in)}</span>
                </span>
                <span className="text-muted">
                  {r.reason}. {ago(r.closed_at)}
                </span>
              </li>
            ))}
          </ul>
        </Block>
      )}
    </>
  );
}

function Inner() {
  const id = useSearchParams().get("id");
  const router = useRouter();
  const toast = useToast();
  const [fast, setFast] = useState(true);
  const { data: s, error, reload } = useApi<AiSpace>(id ? `/missions/${id}` : null, fast ? 2_000 : 10_000);
  const [ask, setAsk] = useState<"" | "cash" | "remove" | "team" | "resume">("");
  const [passcode, setPasscode] = useState("");
  const [problem, setProblem] = useState("");
  const [round, setRound] = useState("");
  const thinking = !!s?.live;
  if (s && thinking !== fast) setFast(thinking);

  async function act(path: string, done: string, body?: object) {
    setProblem("");
    try {
      await post(`/missions/${id}/${path}`, body);
      toast("info", done);
      await reload();
    } catch (e) {
      setProblem(e instanceof ApiError ? e.message : "That did not work");
    }
    setAsk("");
  }
  async function stopThinking() {
    const { jobs } = await api<{ jobs: { id: string; kind: string; title: string; status: string }[] }>("/jobs");
    const job = jobs.find((j) => j.kind === "ai_space" && j.title.startsWith(`${s?.name} `) && ["queued", "running"].includes(j.status));
    if (job) await post(`/jobs/${job.id}/cancel`);
    await reload();
  }

  if (!s) return <Page title="AI space" back={{ href: "/spaces", label: "Spaces" }}>{error || !id ? <ErrorNote retry={reload}>{error || "No space was chosen."}</ErrorNote> : <Loading shape="figure" />}</Page>;
  const st = statusOf(s);
  const latest = s.cycles[0];
  const cycle = s.cycles.find((c) => c.id === round) ?? latest;
  const withOdds = s.cycles.find((c) => c.odds && c.chosen.length);

  return (
    <Page
      title={s.name}
      back={{ href: "/spaces", label: "Spaces" }}
      actions={
        <>
          {s.status === "alive" && !thinking && <Button small onClick={() => act("think", "Research round started")}>Run a round now</Button>}
          {s.status === "alive" && <Button small onClick={() => act("pause", "Paused")}>Pause</Button>}
          {(s.status === "paused" || s.status === "cashed_out") && (
            <Button small look="primary" onClick={() => (s.venue === "broker_live" ? setAsk("resume") : void act("resume", "Running again"))}>
              Resume
            </Button>
          )}
          {s.status !== "dead" && <Button small onClick={() => setAsk("team")}>Models</Button>}
          <Menu
            label="More actions"
            items={[
              ...(s.status === "alive" || s.status === "paused" ? [{ label: "Close space…", destructive: true, onSelect: () => setAsk("cash") }] : []),
              ...((s.status === "dead" || s.status === "cashed_out") && !s.sleeves.length ? [{ label: "Remove space…", destructive: true, onSelect: () => setAsk("remove") }] : []),
            ]}
          />
        </>
      }
      inspector={<Inspector s={s} />}
      inspectorLabel="Details and log"
    >
      <ErrorNote>{problem}</ErrorNote>
      <div className="flex flex-wrap items-end justify-between gap-x-12 gap-y-4">
        <div>
          <p className="type-wide text-figure font-medium">{money(s.value)}</p>
          <p className="mt-1 flex flex-wrap gap-x-5 text-soft">
            <span className={st.cls}>{st.text}</span>
            {s.venue === "broker_live" && <span className="font-medium text-warn">Real money</span>}
            <span className={tone(s.day_return)}>{pctChange(s.day_return, 2)} today</span>
            <span className={tone(s.value - s.capital)}>{pctChange(s.total_return, 2)} since start</span>
          </p>
        </div>
        <div className="min-w-80 flex-1">
          <LifeLine space={s} />
        </div>
      </div>

      {s.status === "dead" && (
        <div className="mt-6">
          <p className="type-wide dot font-semibold [--dot:var(--down)]">Closed at its floor</p>
          <p className="mt-1 text-soft">
            {s.end_reason}. It never borrowed, so nothing is owed. {s.sleeves.length > 0 && "Its last holdings are being sold."}
          </p>
        </div>
      )}

      {s.live && (
        <Section
          title={s.stage || "Researching"}
          className="mt-8"
          note="Ideas appear as they are tested. Only the earlier part of history decides who wins; the sealed part is never touched."
          actions={
            <Button small look="quiet" onClick={() => void stopThinking()}>
              Stop this round
            </Button>
          }
        >
          <Round cycle={s.live} live />
          {!s.live.ideas.length && <p className="text-muted">Nothing to show yet. This part can take a minute or two.</p>}
        </Section>
      )}

      {s.curve.length > 2 && (
        <div className="mt-6">
          <TimeChart
            title={`Value of ${s.name}`}
            height={260}
            times={s.curve.map((p) => p.at)}
            format={(v) => money(v, v >= 1000 ? 0 : 2)}
            timeLabel={moment}
            series={[
              { key: "e", label: s.name, color: "var(--strategy)", values: s.curve.map((p) => p.equity) },
              { key: "b", label: "Holding SPY", color: "var(--muted)", values: s.curve.map((p) => p.benchmark) },
            ]}
          />
        </div>
      )}

      {(s.sleeves.length > 0 || s.plan.length > 0) && (
        <Section title="Active strategies" note="Each strategy has its own share of the money and its own loss limit.">
          <div className={table.wrap}>
            <table className={table.root}>
              <thead className={table.head}>
                <tr>
                  <th>Strategy</th>
                  <th>Written by</th>
                  <th>Holding</th>
                  <th className="text-right">Value</th>
                  <th className="text-right">Since start</th>
                  <th className="text-right">Below peak</th>
                  <th>Against its backtest</th>
                </tr>
              </thead>
              <tbody>
                {s.sleeves.map((v) => (
                  <tr key={v.space_id} className={table.row}>
                    <td className="font-medium">
                      <Link href={`/space?id=${v.space_id}`} className="hover:underline">
                        {v.name}
                      </Link>
                      <span className="block text-body text-muted">{MARKET_NAMES[v.market]}</span>
                    </td>
                    <td className="text-soft">{authorName(v.author)}</td>
                    <td className="text-soft">{v.space.holdings.length ? v.space.holdings.map((h) => h.symbol).join(", ") : v.space.waiting_orders ? "Orders waiting for the market" : "Cash, waiting for a signal"}</td>
                    <td className="text-right font-semibold">{money(v.space.equity)}</td>
                    <td className={cn("text-right", tone(v.space.total_return))}>{pctChange(v.space.total_return, 2)}</td>
                    <td className="text-right text-soft">
                      {pct(Math.abs(v.space.drawdown))} of {pct(v.space.limits.max_drawdown, 0)}
                    </td>
                    <td className="text-soft">{!v.tracking || v.tracking.in_range === null ? "Too early" : v.tracking.in_range ? "As expected" : "Outside its range"}</td>
                  </tr>
                ))}
                {s.plan.map((p) => (
                  <tr key={p.name} className={table.row}>
                    <td className="font-medium">{p.name}</td>
                    <td colSpan={6} className="text-muted">
                      Starts with {pct(p.weight, 0)} of the money in a moment
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-2 text-body text-muted">{money(s.cash)} is in cash.</p>
        </Section>
      )}

      {withOdds && s.status !== "dead" && <OddsPanel cycle={withOdds} space={s} />}

      {cycle && (
        <Section
          title={cycle === latest ? "Latest research round" : "Earlier research round"}
          note={`${TRIGGERS[cycle.trigger]}, ${moment(cycle.at)}. ${cycle.models.length ? cycle.models.join(" + ") : "Built-in rules"}, ${Math.round(cycle.seconds)} seconds${cycle.cost_usd ? `, ${money(cycle.cost_usd, 3)}` : ""}.${s.next_cycle_at && s.status === "alive" ? ` Next one ${moment(s.next_cycle_at)}.` : ""}`}
          actions={
            s.cycles.length > 1 && (
              <Select
                label="Choose a round"
                className="max-w-96"
                value={cycle.id}
                onChange={setRound}
                options={s.cycles.map((c) => ({ id: c.id, label: `${moment(c.at)}: ${c.chosen.length ? c.chosen.join(", ").slice(0, 50) : "nothing new"}` }))}
              />
            )
          }
        >
          <Round cycle={cycle} />
        </Section>
      )}

      {ask === "team" && <TeamDialog space={s} onClose={() => setAsk("")} onDone={() => void reload()} />}
      {ask === "cash" && (
        <Dialog title="Close this space?" onClose={() => setAsk("")}>
          <p className="text-soft">It sells everything at the next available price and stops. You can start it again later.</p>
          <div className="mt-5 flex justify-end gap-2">
            <Button look="quiet" onClick={() => setAsk("")}>
              Cancel
            </Button>
            <Button look="destroy" onClick={() => act("cash-out", "Selling everything")}>
              Sell everything
            </Button>
          </div>
        </Dialog>
      )}
      {ask === "resume" && (
        <Dialog title="Trade real money again?" onClose={() => setAsk("")}>
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              void act("resume", "Running again", { passcode }).then(() => setPasscode(""));
            }}
          >
            <p className="text-soft">It goes back to trading {money(s.value)} in your broker account. You can lose all of it.</p>
            <Field label="Passcode">
              <input type="password" autoComplete="off" className={inputClass} value={passcode} required onChange={(e) => setPasscode(e.target.value)} />
            </Field>
            <div className="flex justify-end gap-2">
              <Button look="quiet" onClick={() => setAsk("")}>
                Cancel
              </Button>
              <Button look="destroy" type="submit">
                Resume with real money
              </Button>
            </div>
          </form>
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
                del(`/missions/${s.id}`)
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

export default function AiSpacePage() {
  return (
    <Suspense fallback={<Loading />}>
      <Inner />
    </Suspense>
  );
}
