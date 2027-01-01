"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Ago, Button, DataTable, ErrorNote, Loading, Page, SettingRow, Switch, Tabs, type DataColumn } from "@/components/ui";
import { useToast } from "@/components/ToastProvider";
import { api, post, put } from "@/lib/api";
import { cn, moment, pctChange, price, ratio, toneOfPct } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useLayout } from "@/lib/layout";

interface Score {
  calls: number;
  scored: number;
  right: number;
  edge: number;
  t: number;
  proven: boolean;
}
interface Call {
  id: string;
  source_name: string;
  title: string;
  url: string;
  symbol: string;
  benchmark: string;
  direction: "up" | "down";
  days: number;
  strength: number;
  why: string;
  model: string;
  made_at: string;
  state: "waiting" | "open" | "scored" | "dropped";
  price: number | null;
  due_at: string | null;
  edge: number | null;
  note: string;
}
interface News {
  id: string;
  source_name: string;
  title: string;
  summary: string;
  url: string;
  seen_at: string;
}
interface Source {
  id: string;
  name: string;
  group: string;
  last_read: string | null;
  problem: string;
  items: number;
  record: Score;
}
interface View {
  on: boolean;
  problem: string;
  last_thought: string | null;
  needed: number;
  record: Score;
  sources: Source[];
  calls: Call[];
  items: News[];
}

const wide = "hidden @3xl:table-cell";
const STATE = { waiting: "Waiting for a price", open: "Running", scored: "Scored", dropped: "No price" };

const CALLS: DataColumn<Call>[] = [
  { id: "made", label: "Made", by: (c) => c.made_at, look: "whitespace-nowrap text-muted", cell: (c) => moment(c.made_at) },
  {
    id: "symbol",
    label: "Symbol",
    by: (c) => c.symbol,
    look: "font-medium",
    cell: (c) => (
      <Link href={`/chart?symbol=${encodeURIComponent(c.symbol)}`} className="hover:underline">
        {c.symbol}
      </Link>
    ),
  },
  { id: "call", label: "Call", by: (c) => c.direction, cell: (c) => <span className={c.direction === "up" ? "text-up" : "text-down"}>{c.direction === "up" ? "Up" : "Down"}</span> },
  { id: "days", label: "Days", title: "Trading days it has to come true", number: true, by: (c) => c.days, cell: (c) => c.days },
  { id: "state", label: "State", by: (c) => c.state, look: "whitespace-nowrap text-soft", tip: (c) => c.note || (c.due_at ? `Scored after ${moment(c.due_at)}` : ""), cell: (c) => STATE[c.state] },
  { id: "edge", label: "Result", title: "Against just holding, after costs", number: true, by: (c) => c.edge, cell: (c) => (c.edge === null ? <span className="text-muted">–</span> : <span className={toneOfPct(c.edge)}>{pctChange(c.edge, 2)}</span>) },
  { id: "from", label: "Source", by: (c) => c.source_name, className: wide, look: "whitespace-nowrap text-soft", cell: (c) => c.source_name },
  { id: "why", label: "Why", className: cn(wide, "w-full"), look: "max-w-0 truncate", tip: (c) => c.why, cell: (c) => c.why },
];
const SOURCES = (needed: number): DataColumn<Source>[] => [
  { id: "name", label: "Source", by: (s) => s.name, look: "font-medium whitespace-nowrap", cell: (s) => <span>{s.name}</span> },
  { id: "group", label: "Kind", by: (s) => s.group, look: "text-soft", cell: (s) => s.group },
  { id: "read", label: "Last read", by: (s) => s.last_read, look: "whitespace-nowrap", cell: (s) => (s.problem ? <span className="text-warn">{s.problem}</span> : s.last_read ? <Ago at={s.last_read} className="text-soft" /> : <span className="text-muted">Not yet</span>) },
  { id: "items", label: "Headlines", number: true, by: (s) => s.items, cell: (s) => s.items },
  { id: "calls", label: "Calls", number: true, by: (s) => s.record.calls, cell: (s) => s.record.calls },
  { id: "scored", label: "Scored", number: true, by: (s) => s.record.scored, cell: (s) => `${s.record.scored} of ${needed}` },
  { id: "edge", label: "Average result", title: "Against just holding, after costs", number: true, by: (s) => (s.record.scored ? s.record.edge : null), cell: (s) => (s.record.scored ? <span className={toneOfPct(s.record.edge)}>{pctChange(s.record.edge, 2)}</span> : <span className="text-muted">–</span>) },
  { id: "proven", label: "Trusted", by: (s) => Number(s.record.proven), look: "text-soft", cell: (s) => (s.record.proven ? "Yes" : "Not yet") },
];

/** The newest call in full, since the reason is the interesting part. */
function Details({ c }: { c: Call }) {
  return (
    <div className="space-y-4 px-4 py-3">
      <div>
        <p className="text-section font-medium">
          {c.symbol} <span className={c.direction === "up" ? "text-up" : "text-down"}>{c.direction === "up" ? "up" : "down"}</span> within {c.days} {c.days === 1 ? "day" : "days"}
        </p>
        <p className="mt-1">{c.why}</p>
      </div>
      <div>
        <p className="text-muted">{c.source_name}</p>
        {c.url ? (
          <a href={c.url} target="_blank" rel="noreferrer" className="underline underline-offset-2">
            {c.title}
          </a>
        ) : (
          <p>{c.title}</p>
        )}
      </div>
      <dl className="space-y-1">
        {(
          [
            ["Made", moment(c.made_at)],
            ["Starts at", c.price === null ? "The next price" : price(c.price)],
            ["Scored after", c.due_at ? moment(c.due_at) : "–"],
            ["Compared with", c.benchmark],
            ["Model", c.model],
          ] as const
        ).map(([k, v]) => (
          <div key={k} className="flex justify-between gap-4">
            <dt className="text-muted">{k}</dt>
            <dd className="min-w-0 text-right">{v}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

export default function WatcherPage() {
  const toast = useToast();
  const { data, error, reload } = useApi<View>("/watcher", 30_000);
  const [tab, setTab] = useLayout<string>("watcher.tab", "calls");
  const [picked, setPicked] = useState("");
  const [job, setJob] = useState("");
  const call = useMemo(() => data?.calls.find((c) => c.id === picked) ?? data?.calls[0], [data, picked]);

  useEffect(() => {
    if (!job) return;
    const timer = setInterval(async () => {
      const now = await api<{ status: string; error: string }>(`/jobs/${job}`).catch(() => null);
      if (!now || now.status === "queued" || now.status === "running") return;
      setJob("");
      if (now.status === "failed") toast("bad", "Could not read the news", now.error);
      await reload();
    }, 1500);
    return () => clearInterval(timer);
  }, [job, reload, toast]);

  const act = async (what: Promise<unknown>) => {
    try {
      await what;
      await reload();
    } catch (e) {
      toast("bad", "Not changed", e instanceof Error ? e.message : undefined);
    }
  };
  if (!data) return <Page title="Watcher">{error ? <ErrorNote retry={reload}>{error}</ErrorNote> : <Loading />}</Page>;
  const r = data.record;
  return (
    <Page
      title="Watcher"
      flush
      help="Reads public news, government and startup feeds and lets your AI model say what could move. It trades nothing. Every call is timed and compared with just holding, and a source is trusted only after many good calls."
      views={
        <Tabs
          label="Watcher"
          value={tab}
          onChange={setTab}
          options={[
            { id: "calls", label: "Calls" },
            { id: "news", label: "News" },
            { id: "sources", label: "Sources" },
          ]}
        />
      }
      actions={
        <Button small busy={!!job} onClick={() => void act(post<{ job_id: string }>("/watcher/look").then((j) => setJob(j.job_id)))}>
          Look now
        </Button>
      }
      inspector={call && <Details c={call} />}
      inspectorLabel="Call"
    >
      <div className="px-4">
        <SettingRow
          name="Keep watching"
          note={
            data.problem ||
            (r.scored
              ? `${r.scored} calls scored: ${r.right} right, ${pctChange(r.edge, 2)} each against just holding, t ${ratio(r.t)}. ${r.proven ? "That is a real edge so far." : "Not enough to trust yet."}`
              : "No call is scored yet. Uses your AI model about once an hour while it is on.")
          }
        >
          <Switch label="Keep watching" on={data.on} onChange={(on) => void act(put("/watcher", { on }))} />
        </SettingRow>
      </div>
      {tab === "sources" ? (
        <DataTable name="watcher.sources" rows={data.sources} columns={SOURCES(data.needed)} rowKey={(s) => s.id} title={(s) => s.name} />
      ) : tab === "news" ? (
        data.items.length ? (
          <ul>
            {data.items.map((n) => (
              <li key={n.id} className="flex items-baseline gap-4 border-b border-line px-4 py-1.5">
                <span className="w-24 shrink-0 text-meta text-muted">{moment(n.seen_at)}</span>
                <span className="w-44 shrink-0 truncate text-soft">{n.source_name}</span>
                <span className="min-w-0 flex-1 truncate" title={n.summary}>
                  {n.url ? (
                    <a href={n.url} target="_blank" rel="noreferrer" className="hover:underline">
                      {n.title}
                    </a>
                  ) : (
                    n.title
                  )}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="px-4 py-3 text-muted">Nothing read yet. Press Look now.</p>
        )
      ) : data.calls.length ? (
        <DataTable name="watcher.calls" rows={data.calls} columns={CALLS} rowKey={(c) => c.id} title={(c) => `${c.symbol} ${c.direction}`} selected={(c) => c.id === call?.id} onOpen={(c) => setPicked(c.id)} />
      ) : (
        <p className="px-4 py-3 text-muted">No calls yet. Press Look now, or switch it on.</p>
      )}
    </Page>
  );
}
