"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { IdeaViews } from "@/components/IdeaViews";
import { Rules } from "@/components/Rules";
import { Button, Dialog, ErrorNote, GradeMark, PassMark, Tabs, table } from "@/components/ui";
import type { Cycle, Idea } from "@/lib/api";
import { cn, pct, ratio, tone } from "@/lib/format";
import { MARKET_NAMES, authorName, isModel } from "./labels";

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
                  <button type="button" className="block w-full truncate text-left font-medium hover:underline" title={i.name} onClick={() => setOpen(i)}>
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

/** One research round: what it decided, why, and every idea it tried. */
export function Round({ cycle, live = false }: { cycle: Cycle; live?: boolean }) {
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

