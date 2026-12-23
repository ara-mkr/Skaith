"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { TRIGGERS, statusOf, teamName } from "@/components/ai-spaces/labels";
import { Outlook } from "@/components/ai-spaces/Outlook";
import { Round } from "@/components/ai-spaces/Round";
import { Retired, Strategies } from "@/components/ai-spaces/Strategies";
import { TeamDialog } from "@/components/ai-spaces/TeamDialog";
import { Timeline } from "@/components/ai-spaces/Timeline";
import { TimeChart } from "@/components/charts";
import { LifeLine } from "@/components/LifeLine";
import { VENUES } from "@/components/SpaceTable";
import { useToast } from "@/components/ToastProvider";
import { useCurve } from "@/components/useCurve";
import { Ago, Block, Button, CopyNumber, Dialog, Empty, ErrorNote, Facts, Field, Loading, Menu, Page, PaneBar, Section, Select, Tabs, inputClass } from "@/components/ui";
import { ApiError, api, del, post, type AiSpace } from "@/lib/api";
import { cn, moment, money, moneyChange, pctChange, toneOfPct } from "@/lib/format";
import { useApi } from "@/lib/hooks";

type View = "overview" | "research" | "outlook";
type Tab = "strategies" | "timeline" | "retired";

function Inspector({ s }: { s: AiSpace }) {
  const latest = s.cycles[0];
  return (
    <>
      <Block title="About">
        <Facts
          rows={[
            ["Models", teamName(s.team)],
            ["Money", <span key="money" className={cn(s.venue === "broker_live" && "font-medium text-warn")}>{VENUES[s.venue]}</span>],
            ["Started", <Ago key="started" at={s.created_at} />],
            ["With", money(s.capital)],
            ["Closes at", money(s.floor_value)],
            ["Cash", money(s.cash)],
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
      {latest && (
        <Block title="Research">
          <Facts
            rows={[
              ["Last round", <Ago key="last" at={latest.at} />],
              ...(s.next_cycle_at && s.status === "alive" ? ([["Next round", moment(s.next_cycle_at)]] as [string, string][]) : []),
              ["Rounds", s.cycles.length],
            ]}
          />
          {latest.decision && <p className="mt-2 text-soft">{latest.decision}</p>}
        </Block>
      )}
    </>
  );
}

function Inner() {
  const params = useSearchParams();
  const id = params.get("id");
  const router = useRouter();
  const toast = useToast();
  const [fast, setFast] = useState(true);
  const { data: s, error, reload } = useApi<AiSpace>(id ? `/missions/${id}` : null, fast ? 2_000 : 10_000);
  const [ask, setAsk] = useState<"" | "cash" | "remove" | "team" | "resume">("");
  const [passcode, setPasscode] = useState("");
  const [problem, setProblem] = useState("");
  const [round, setRound] = useState("");
  const [view, setView] = useState<View>("overview");
  const [tab, setTab] = useState<Tab>("strategies");
  const { points, cursor, then, ranges } = useCurve(s?.curve, "ai-space");
  const working = !!s?.live;
  if (s && working !== fast) setFast(working);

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
  async function stopRound() {
    const { jobs } = await api<{ jobs: { id: string; kind: string; title: string; status: string }[] }>("/jobs");
    const job = jobs.find((j) => j.kind === "ai_space" && j.title.startsWith(`${s?.name} `) && ["queued", "running"].includes(j.status));
    if (job) await post(`/jobs/${job.id}/cancel`);
    await reload();
  }

  // Asked for from a menu elsewhere. The question still has to be answered here.
  const asking = params.get("ask") === "sell" && (s?.status === "alive" || s?.status === "paused");
  useEffect(() => {
    if (!asking) return;
    setAsk("cash");
    router.replace(`/ai-space?id=${id}`);
  }, [asking, id, router]);

  if (!s) return <Page title="AI space" back={{ href: "/spaces", label: "Spaces" }}>{error || !id ? <ErrorNote retry={reload}>{error || "No space was chosen."}</ErrorNote> : <Loading shape="figure" />}</Page>;
  const st = statusOf(s);
  const latest = s.cycles[0];
  const cycle = s.cycles.find((c) => c.id === round) ?? latest;
  const withOdds = s.status === "dead" ? undefined : s.cycles.find((c) => c.odds && c.chosen.length);
  const shown = view === "outlook" && !withOdds ? "overview" : view;
  const lower = tab === "retired" && !s.retired.length ? "strategies" : tab;

  return (
    <Page
      title={s.name}
      back={{ href: "/spaces", label: "Spaces" }}
      name="ai-space"
      fill={shown === "overview"}
      views={
        <Tabs
          label="Show"
          value={shown}
          onChange={setView}
          options={[
            { id: "overview", label: "Overview" },
            { id: "research", label: "Research" },
            ...(withOdds ? [{ id: "outlook" as const, label: "Outlook" }] : []),
          ]}
        />
      }
      actions={
        <>
          {s.status === "alive" && <Button small onClick={() => act("pause", "Paused")}>Pause</Button>}
          {(s.status === "paused" || s.status === "cashed_out") && (
            <Button small look="primary" onClick={() => (s.venue === "broker_live" ? setAsk("resume") : void act("resume", "Resumed"))}>
              Resume{s.venue === "broker_live" && "…"}
            </Button>
          )}
          <Menu
            label="More actions"
            items={[
              ...(s.status === "alive" && !working ? [{ label: "Run a research round now", onSelect: () => void act("think", "Research round started") }] : []),
              ...(working ? [{ label: "Stop this research round", onSelect: () => void stopRound() }] : []),
              ...(s.status !== "dead" ? [{ label: "Change models…", onSelect: () => setAsk("team") }] : []),
              ...(s.status === "alive" || s.status === "paused" ? [{ label: "Close space…", destructive: true, onSelect: () => setAsk("cash") }] : []),
              ...((s.status === "dead" || s.status === "cashed_out") && !s.sleeves.length ? [{ label: "Remove space…", destructive: true, onSelect: () => setAsk("remove") }] : []),
            ]}
          />
        </>
      }
      inspector={<Inspector s={s} />}
      inspectorLabel="Details"
      lower={
        shown === "overview" && (
          <>
            <PaneBar>
              <Tabs
                label="Show below"
                value={lower}
                onChange={setTab}
                options={[
                  { id: "strategies", label: "Strategies" },
                  { id: "timeline", label: "Timeline" },
                  ...(s.retired.length ? [{ id: "retired" as const, label: "Retired" }] : []),
                ]}
              />
            </PaneBar>
            <div className="@container min-h-0 flex-1 overflow-auto">
              {lower === "strategies" && <Strategies s={s} />}
              {lower === "timeline" && (
                <Timeline
                  s={s}
                  onRound={(next) => {
                    setRound(next);
                    setView("research");
                  }}
                />
              )}
              {lower === "retired" && <Retired s={s} />}
            </div>
          </>
        )
      }
    >
      <ErrorNote>{problem}</ErrorNote>
      {shown === "overview" && (
        <>
          <div className="shrink-0">
            <LifeLine space={s} />
            <div className="mt-4 flex flex-wrap items-end justify-between gap-x-8 gap-y-2">
              <div>
                <p className="type-wide text-figure font-medium"><CopyNumber value={then ? then.equity : s.value}>{money(then ? then.equity : s.value)}</CopyNumber></p>
                <p className="mt-1 flex flex-wrap gap-x-5 text-soft">
                  {then ? (
                    <>
                      <span>{moment(then.at)}</span>
                      <span>Holding SPY {money(then.benchmark)}</span>
                    </>
                  ) : (
                    <>
                      <span className={st.cls}>{st.text}</span>
                      {s.venue === "broker_live" && <span className="font-medium text-warn">Real money</span>}
                      <span className={toneOfPct(s.day_return)}>{pctChange(s.day_return, 2)} today</span>
                      <span className={toneOfPct(s.total_return)}>{pctChange(s.total_return, 2)} since start</span>
                    </>
                  )}
                </p>
              </div>
              {points.length > 2 && ranges}
            </div>
            {working && (
              <p role="status" className="mt-2 flex items-center gap-4">
                <span className="truncate">{s.stage || "Starting a research round"}</span>
                <button type="button" onClick={() => setView("research")} className="shrink-0 text-soft underline underline-offset-2 hover:text-ink">
                  Open research
                </button>
              </p>
            )}
            {s.status === "dead" && <p className="mt-2 text-soft">{s.end_reason}. It never borrowed, so nothing is owed. {s.sleeves.length > 0 && "Its last holdings are being sold."}</p>}
          </div>
          <div className="mt-4 flex min-h-32 flex-1 flex-col">
            {points.length > 2 ? (
              <TimeChart
                title={`Value of ${s.name}`}
                height="fill"
                names
                cursor={cursor}
                times={points.map((p) => p.at)}
                format={(v) => money(v, v >= 1000 ? 0 : 2)}
                timeLabel={moment}
                series={[
                  { key: "e", label: "This space", color: "var(--strategy)", values: points.map((p) => p.equity) },
                  { key: "b", label: "Holding SPY", color: "var(--muted)", values: points.map((p) => p.benchmark) },
                ]}
              />
            ) : (
              <p className="text-soft">The value chart appears after the first few price updates.</p>
            )}
          </div>
        </>
      )}

      {shown === "research" && (
        <>
          {s.live && (
            <Section
              title={s.stage || "Starting a research round"}
              note="Ideas appear as they are tested. Only the earlier part of history decides which is selected. The sealed part is never touched."
              actions={
                <Button small onClick={() => void stopRound()}>
                  Stop this round
                </Button>
              }
            >
              <Round cycle={s.live} live />
              {!s.live.ideas.length && <Loading />}
            </Section>
          )}
          {cycle ? (
            <Section
              title={cycle === latest ? "Latest round" : `Round of ${moment(cycle.at)}`}
              note={`${TRIGGERS[cycle.trigger]}, ${moment(cycle.at)}. ${teamName(cycle.models)}, ${Math.round(cycle.seconds)} seconds${cycle.cost_usd ? `, ${money(cycle.cost_usd, 3)}` : ""}.`}
              actions={
                s.cycles.length > 1 && (
                  <Select
                    label="Choose a round"
                    className="max-w-96"
                    value={cycle.id}
                    onChange={setRound}
                    options={s.cycles.map((c) => ({ id: c.id, label: `${moment(c.at)}: ${c.chosen.length ? c.chosen.join(", ").slice(0, 50) : "kept none"}` }))}
                  />
                )
              }
            >
              <Round cycle={cycle} />
            </Section>
          ) : (
            !s.live && (
              <Empty title="No research yet" action={s.status === "alive" && <Button onClick={() => void act("think", "Research round started")}>Run a research round now</Button>}>
                Each round tests new ideas and decides which strategies to keep.
              </Empty>
            )
          )}
        </>
      )}

      {shown === "outlook" && withOdds && <Outlook cycle={withOdds} space={s} />}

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
        <Dialog title="Resume with real money?" onClose={() => setAsk("")}>
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              void act("resume", "Resumed", { passcode }).then(() => setPasscode(""));
            }}
          >
            <p className="text-soft">The space trades {money(s.value)} in your broker account again. You can lose all of it.</p>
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
