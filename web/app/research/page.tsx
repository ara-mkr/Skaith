"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { Spark } from "@/components/charts";
import { StrategyEditor } from "@/components/editor";
import { Button, Empty, ErrorNote, GradeMark, JobBar, Loading, Page, Section } from "@/components/ui";
import { post, type CatalogItem, type Job, type RunRow, type SearchRow, type Spec } from "@/lib/api";
import { ago } from "@/lib/format";
import { useApi, useJob } from "@/lib/hooks";
import { RunsTable } from "@/components/research/RunsTable";
import { SearchDialog } from "@/components/research/SearchDialog";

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
