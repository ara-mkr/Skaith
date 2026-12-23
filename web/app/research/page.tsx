"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { StrategyEditor } from "@/components/editor";
import { RunsTable } from "@/components/research/RunsTable";
import { SearchDialog } from "@/components/research/SearchDialog";
import { SearchesTable } from "@/components/research/SearchesTable";
import { StrategyDetails } from "@/components/research/StrategyDetails";
import { StrategyTable } from "@/components/research/StrategyTable";
import { Button, Empty, ErrorNote, Find, JobBar, Loading, Page, PaneBar, Tabs } from "@/components/ui";
import { api, post, type CatalogItem, type Job, type Report, type RunRow, type SearchRow, type Spec } from "@/lib/api";
import { run, useCommand } from "@/lib/commands";
import { useApi, useJob } from "@/lib/hooks";
import { useLayout } from "@/lib/layout";

type View = "strategies" | "reports" | "searches";
const VIEWS: { id: View; label: string }[] = [
  { id: "strategies", label: "Strategies" },
  { id: "reports", label: "Reports" },
  { id: "searches", label: "Searches" },
];

/** The whole label where there is room for it, and only its verb in a narrow window. */
const Label = ({ verb, rest }: { verb: string; rest: string }) => (
  <span>
    {verb}
    <span className="hidden min-[1000px]:inline"> {rest}</span>…
  </span>
);

export default function ResearchPage() {
  const router = useRouter();
  const catalog = useApi<{ strategies: CatalogItem[] }>("/strategies");
  const runs = useApi<{ runs: RunRow[] }>("/research/runs");
  const searches = useApi<{ searches: SearchRow[] }>("/research/searches");
  const [saved, setView] = useLayout<string>("research.view", "strategies");
  const view = VIEWS.find((v) => v.id === saved)?.id ?? "strategies";
  const [picked, setPicked] = useState("");
  const [searching, setSearching] = useState(false);
  const [editing, setEditing] = useState<Spec | null>(null);
  const [query, setQuery] = useState("");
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

  // A test goes on when you leave this screen, so pick it up again on the way back.
  useEffect(() => {
    let here = true;
    api<{ jobs: Job[] }>("/jobs")
      .then(({ jobs }) => {
        const going = jobs.find((j) => /^(backtest|search)$/.test(j.kind) && /^(queued|running)$/.test(j.status));
        if (here && going) follow(going);
      })
      .catch(() => {
        // The lists on this screen already say when the engine is not answering.
      });
    return () => {
      here = false;
    };
  }, [follow]);

  async function test(body: { strategy_id?: string; spec?: Spec }) {
    if (active) return;
    setError("");
    setEditing(null);
    try {
      follow(await post<Job>("/research/runs", body));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start the test");
    }
  }

  const items = catalog.data?.strategies ?? [];
  const chosen = items.find((s) => s.id === picked) ?? items[0];
  const copyOf = (spec: Spec) => setEditing({ ...spec, name: `${spec.name}, mine` });
  const wanted = query.trim().toLowerCase();
  const found = (runs.data?.runs ?? []).filter((r) => !wanted || r.name.toLowerCase().includes(wanted) || r.universe.some((u) => u.toLowerCase().includes(wanted)));
  const blank = items[0]?.spec;
  const build = blank && !active ? () => setEditing({ ...blank, name: "My strategy", thesis: "" }) : null;
  const copy = view === "strategies" && chosen && !active ? () => copyOf(chosen.spec) : null;
  useCommand("new-strategy", build);
  useCommand("duplicate", copy);

  const list = { strategies: catalog, reports: runs, searches }[view];
  const search = (label: ReactNode) => (
    <Button small onClick={() => setSearching(true)} disabled={active} aria-label="Search for a strategy" title="Search for a strategy…">
      {label}
    </Button>
  );

  return (
    <Page
      title="Research"
      help="Published ideas come with their textbook settings, and every test is kept, including the bad ones. Hiding failures is how people fool themselves."
      views={<Tabs label="Show" value={view} options={VIEWS} onChange={setView} />}
      flush
      actions={
        <>
          {search(<Label verb="Search" rest="for a strategy" />)}
          <Button small look="primary" disabled={!build} onClick={() => build?.()} aria-label="Build a strategy" title="Build a strategy…  ⌘N">
            <Label verb="Build" rest="a strategy" />
          </Button>
        </>
      }
      inspectorLabel="Strategy"
      inspector={
        view === "strategies" &&
        chosen && <StrategyDetails item={chosen} busy={active} onTest={() => void test({ strategy_id: chosen.id })} onEdit={() => copy?.()} />
      }
    >
      <div className="space-y-3 px-6 py-3 empty:hidden">
        {error && <ErrorNote>{error}</ErrorNote>}
        {list.error && <ErrorNote retry={list.reload}>{list.error}</ErrorNote>}
        {job && (active || job.status === "failed") && <JobBar job={job} onCancel={() => void post(`/jobs/${job.id}/cancel`)} />}
      </div>

      {!list.data ? (
        !list.error && (
          <div className="px-6">
            <Loading />
          </div>
        )
      ) : view === "strategies" ? (
        <StrategyTable
          items={items}
          selected={chosen?.id ?? ""}
          onSelect={setPicked}
          onOpen={(id) => {
            setPicked(id);
            run("show-inspector");
          }}
          onCopy={(s) => !active && copyOf(s.spec)}
          onTest={(s) => void test({ strategy_id: s.id })}
        />
      ) : view === "reports" ? (
        runs.data?.runs.length ? (
          <>
          <PaneBar>
            <Find label="Filter the reports" value={query} onChange={setQuery} />
            {wanted && (
              <span className="text-muted">
                {found.length} of {runs.data.runs.length}
              </span>
            )}
          </PaneBar>
          <RunsTable
            runs={found}
            onCopy={(id) =>
              void api<Report>(`/research/runs/${id}`)
                .then((r) => copyOf(r.spec))
                .catch((e: Error) => setError(e.message))
            }
          />
          </>
        ) : (
          <div className="px-6">
            <Empty title="No reports yet" action={<Button onClick={() => setView("strategies")}>Choose a strategy to test</Button>}>
              Every test you run is kept here.
            </Empty>
          </div>
        )
      ) : searches.data?.searches.length ? (
        <SearchesTable searches={searches.data.searches} />
      ) : (
        <div className="px-6">
          <Empty title="No searches yet" action={search("Search for a strategy…")}>
            A search tries many ideas and keeps the best one, if any is good enough.
          </Empty>
        </div>
      )}

      {searching && (
        <SearchDialog
          onClose={() => setSearching(false)}
          onStart={async (goal) => {
            follow(await post<Job>("/research/searches", goal));
            setSearching(false);
          }}
        />
      )}
      {editing && <StrategyEditor start={editing} onClose={() => setEditing(null)} onTest={(spec) => void test({ spec })} />}
    </Page>
  );
}
