"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { Spark } from "@/components/charts";
import { StrategyEditor } from "@/components/StrategyEditor";
import { Button, Dialog, Empty, ErrorNote, Field, GradeMark, JobBar, Loading, Page, Section, inputClass, table } from "@/components/ui";
import { post, type CatalogItem, type Job, type RunRow, type SearchRow, type Spec, type Universe } from "@/lib/api";
import { ago, pct, ratio } from "@/lib/format";
import { useApi, useJob } from "@/lib/hooks";

function SearchDialog({ onClose, onStart }: { onClose: () => void; onStart: (goal: object) => Promise<void> }) {
  const { data } = useApi<{ universes: Universe[] }>("/universes");
  const [universe, setUniverse] = useState("cross_asset");
  const [sharpe, setSharpe] = useState("0.7");
  const [drop, setDrop] = useState("25");
  const [attempts, setAttempts] = useState("40");
  const [error, setError] = useState("");
  const picked = data?.universes.find((u) => u.id === universe);
  return (
    <Dialog title="Search for a strategy" onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          onStart({
            universe_id: universe,
            min_sharpe: Number(sharpe),
            max_drawdown: Number(drop) / 100,
            attempts: Number(attempts),
            seed: Math.floor(Math.random() * 1e6),
          }).catch((err: Error) => setError(err.message));
        }}
      >
        <p className="text-soft">
          Helix tries many ideas on the earlier data, picks one, and checks that one on later data. Every idea counts against the
          final score, so more tries mean a higher bar.
        </p>
        <Field label="Trade" hint={picked?.warning || picked?.symbols.join(", ")}>
          <select className={inputClass} value={universe} onChange={(e) => setUniverse(e.target.value)}>
            {data?.universes.map((u) => (
              <option key={u.id} value={u.id}>
                {u.name}
              </option>
            ))}
          </select>
        </Field>
        <div className="grid grid-cols-3 gap-4">
          <Field label="Sharpe at least">
            <input type="number" step="0.1" min={0} max={3} className={inputClass} value={sharpe} onChange={(e) => setSharpe(e.target.value)} />
          </Field>
          <Field label="Worst fall %">
            <input type="number" min={1} max={90} className={inputClass} value={drop} onChange={(e) => setDrop(e.target.value)} />
          </Field>
          <Field label="Ideas to try">
            <input type="number" min={8} max={200} className={inputClass} value={attempts} onChange={(e) => setAttempts(e.target.value)} />
          </Field>
        </div>
        <ErrorNote>{error}</ErrorNote>
        <div className="flex justify-end gap-2">
          <Button look="quiet" onClick={onClose}>
            Cancel
          </Button>
          <Button look="primary" type="submit">
            Start search
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

function RunsTable({ runs }: { runs: RunRow[] }) {
  const router = useRouter();
  return (
    <div className={table.wrap}>
      <table className={table.root}>
        <thead className={table.head}>
          <tr>
            <th>Strategy</th>
            <th>Evidence</th>
            <th className="text-right">Checks</th>
            <th className="text-right">Sharpe</th>
            <th className="text-right">Benchmark</th>
            <th className="text-right">Return a year</th>
            <th className="text-right">Worst fall</th>
            <th>Sealed data</th>
            <th className="text-right">Tested</th>
          </tr>
        </thead>
        <tbody>
          {runs.map((r) => (
            <tr key={r.id} className={`${table.row} cursor-pointer hover:bg-panel`} onClick={() => router.push(`/report?id=${r.id}`)}>
              <td className="max-w-72 truncate font-medium">
                <Link href={`/report?id=${r.id}`} onClick={(e) => e.stopPropagation()}>
                  {r.name}
                </Link>
              </td>
              <td>
                <GradeMark grade={r.grade} />
              </td>
              <td className="text-right">
                {r.checks_passed}/{r.checks_total}
              </td>
              <td className="text-right font-semibold">{ratio(r.sharpe)}</td>
              <td className="text-right text-muted">{ratio(r.benchmark_sharpe)}</td>
              <td className="text-right">{pct(r.cagr)}</td>
              <td className="text-right">{pct(r.max_drawdown, 0)}</td>
              <td className={r.holdout === null ? "text-muted" : r.holdout ? "text-up" : "text-down"}>
                {r.holdout === null ? "Sealed" : r.holdout ? "Held up" : "Failed"}
              </td>
              <td className="text-right whitespace-nowrap text-muted">{ago(r.created_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function ResearchPage() {
  const router = useRouter();
  const catalog = useApi<{ strategies: CatalogItem[] }>("/strategies");
  const runs = useApi<{ runs: RunRow[] }>("/research/runs");
  const searches = useApi<{ searches: SearchRow[] }>("/research/searches");
  const [dialog, setDialog] = useState<"" | "search">("");
  const [editing, setEditing] = useState<Spec | null>(null);
  const [error, setError] = useState("");
  const { job, active, follow } = useJob(
    useCallback(
      (done: Job) => {
        if (done.result?.search_id) router.push(`/search?id=${done.result.search_id}`);
        else if (done.result?.run_id) router.push(`/report?id=${done.result.run_id}`);
      },
      [router],
    ),
  );

  async function test(body: { strategy_id?: string; spec?: Spec }) {
    setError("");
    setEditing(null);
    try {
      follow(await post<Job>("/research/runs", body));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start the test");
    }
  }

  return (
    <Page
      title="Research"
      actions={
        <>
          <Button onClick={() => setDialog("search")} disabled={active}>
            Search for a strategy
          </Button>
          <Button look="primary" disabled={!catalog.data || active} onClick={() => catalog.data && setEditing({ ...catalog.data.strategies[0].spec, name: "My strategy", thesis: "" })}>
            Build a strategy
          </Button>
        </>
      }
    >
      <div className="space-y-3 empty:hidden">
        {error && <ErrorNote>{error}</ErrorNote>}
        {catalog.error && <ErrorNote retry={catalog.reload}>{catalog.error}</ErrorNote>}
        {job && <JobBar job={job} onCancel={() => void post(`/jobs/${job.id}/cancel`)} />}
      </div>

      <Section title="Starting points" className="mt-4" note="Published ideas with their textbook settings. None has been tuned to look good.">
        {!catalog.data ? (
          <Loading />
        ) : (
          <ul className="grid border-t border-line lg:grid-cols-2 lg:gap-x-10">
            {catalog.data.strategies.map((s) => (
              <li key={s.id} className="flex gap-4 border-b border-line py-4">
                <div className="min-w-0 flex-1">
                  <p className="font-semibold">{s.spec.name}</p>
                  <p className="mt-0.5 text-[13.5px] text-soft">{s.spec.thesis}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <Button small onClick={() => test({ strategy_id: s.id })} disabled={active}>
                      Test
                    </Button>
                    <Button small look="quiet" onClick={() => setEditing({ ...s.spec, name: `${s.spec.name}, mine` })} disabled={active}>
                      Edit a copy
                    </Button>
                    {s.latest_run && (
                      <Link href={`/report?id=${s.latest_run.id}`} className="ml-1 text-[13.5px] hover:underline">
                        <GradeMark grade={s.latest_run.grade} />
                      </Link>
                    )}
                  </div>
                </div>
                {s.latest_run && <Spark values={s.latest_run.spark} className="mt-1 hidden h-10 w-28 shrink-0 sm:block" />}
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section title="Reports" note="Every test is kept, including the bad ones. Hiding failures is how people fool themselves.">
        {runs.data ? (
          runs.data.runs.length ? (
            <RunsTable runs={runs.data.runs} />
          ) : (
            <Empty title="No reports yet">Test a starting point above. It takes a few seconds and uses real prices going back decades.</Empty>
          )
        ) : (
          <Loading />
        )}
      </Section>

      {!!searches.data?.searches.length && (
        <Section title="Searches">
          <ul className="border-t border-line">
            {searches.data.searches.map((s) => (
              <li key={s.id} className="border-b border-line">
                <Link href={`/search?id=${s.id}`} className="flex items-baseline justify-between gap-6 py-3 hover:bg-panel">
                  <span className="min-w-0">
                    <span className="font-medium">{s.met_goal ? "Found a candidate" : "Nothing good enough"}</span>
                    <span className="ml-3 text-[13.5px] text-soft">
                      {s.attempts} ideas on {s.symbols.slice(0, 4).join(", ")}
                      {s.symbols.length > 4 && ` and ${s.symbols.length - 4} more`}
                    </span>
                  </span>
                  <span className="shrink-0 text-[13px] text-muted">{ago(s.created_at)}</span>
                </Link>
              </li>
            ))}
          </ul>
        </Section>
      )}

      {dialog === "search" && (
        <SearchDialog
          onClose={() => setDialog("")}
          onStart={async (goal) => {
            follow(await post<Job>("/research/searches", goal));
            setDialog("");
          }}
        />
      )}
      {editing && <StrategyEditor start={editing} onClose={() => setEditing(null)} onTest={(spec) => void test({ spec })} />}
    </Page>
  );
}
