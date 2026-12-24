"use client";

import Link from "next/link";
import { Check } from "lucide-react";
import { Fragment, useDeferredValue, useMemo, useState } from "react";
import { Block, Button, Empty, ErrorNote, Facts, Find, Loading, Page, PaneBar, Select, Tabs, table } from "@/components/ui";
import { entries, type Entry } from "@/lib/activity";
import type { AuditEvent } from "@/lib/api";
import { run } from "@/lib/commands";
import { downloadCsv } from "@/lib/download";
import { cn } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useLayout } from "@/lib/layout";

const VIEWS = [
  { id: "all", label: "All" },
  { id: "order", label: "Orders" },
  { id: "risk", label: "Risk" },
  { id: "kill_switch", label: "Stops" },
  { id: "llm", label: "AI" },
  { id: "promotion", label: "Real money" },
];
/** Records asked for, and rows drawn before "Show more". */
const LATEST = 2000;
const PAGE = 200;

const dayOf = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
const timeOf = (iso: string) => new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
const exact = (iso: string) => new Date(iso).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "long" });
const keyOf = (row: Entry) => {
  const p = row.raw.payload;
  return `${row.raw.timestamp} ${row.raw.action} ${String(p.client_order_id ?? p.space ?? "")} ${row.symbol}`;
};

function Record({ row }: { row: Entry }) {
  return (
    <>
      <Block title={row.event}>
        <Facts
          rows={(
            [
              ["Time", exact(row.raw.timestamp)],
              ["Space", row.space],
              ["Symbol", row.symbol && <Link key="s" href={`/chart?symbol=${encodeURIComponent(row.symbol)}`} className="underline underline-offset-2">{row.symbol}</Link>],
              ["Quantity", row.quantity],
              ["Price", row.price],
              ["Risk check", row.approvedAt && `Passed at ${timeOf(row.approvedAt)}`],
            ] as [string, React.ReactNode][]
          ).filter(([, value]) => value)}
        />
        {row.why && <p className="mt-2 text-soft">{row.why}</p>}
      </Block>
      <Block title="Full record">
        <pre className="font-sans text-meta break-words whitespace-pre-wrap text-soft select-text">{JSON.stringify(row.raw, null, 2)}</pre>
      </Block>
    </>
  );
}

export default function ActivityPage() {
  const [saved, setView] = useLayout<string>("activity.view", "all");
  const view = VIEWS.find((v) => v.id === saved)?.id ?? "all";
  const [picked, setPicked] = useState("");
  const [query, setQuery] = useState("");
  const [day, setDay] = useState("");
  const [count, setCount] = useState(PAGE);
  const { data, error, reload } = useApi<{ events: AuditEvent[]; total: number }>(`/audit?limit=${LATEST}${view === "all" ? "" : `&category=${view}`}`, 20_000);
  // Approvals are folded into their fills, so they are needed even when only orders are shown.
  const risk = useApi<{ events: AuditEvent[] }>(`/audit?limit=${LATEST}&category=risk`, 20_000);
  const all = useMemo(() => entries(data?.events ?? [], risk.data?.events ?? []), [data, risk.data]);
  const days = useMemo(() => [...new Set(all.map((r) => dayOf(r.raw.timestamp)))], [all]);

  const wanted = useDeferredValue(query.trim().toLowerCase());
  const rows = useMemo(
    () =>
      all.filter(
        (r) => (!day || dayOf(r.raw.timestamp) === day) && (!wanted || [r.event, r.space, r.symbol, r.why].some((t) => t.toLowerCase().includes(wanted))),
      ),
    [all, day, wanted],
  );
  const shown = rows.slice(0, count);
  const chosen = rows.find((r) => keyOf(r) === picked) ?? shown[0];
  const filtered = !!wanted || !!day;

  return (
    <Page
      title="Activity"
      help="The permanent record of every decision, order, refusal and AI call. Entries are only ever added, never edited."
      actions={
          <Button
            small
            disabled={!rows.length}
            why="There are no rows to save"
            title="Save these rows as a CSV file"
            onClick={() =>
              downloadCsv("skaith-activity.csv", [
                ["Time", "Event", "Space", "Symbol", "Quantity", "Price", "Why"],
                ...rows.map((r) => [r.raw.timestamp, r.event, r.space, r.symbol, r.quantity.replaceAll(",", ""), r.price.replaceAll(",", ""), r.why]),
              ])
            }
          >
            Export CSV
          </Button>
      }
      flush
      fill
      inspector={chosen && <Record row={chosen} />}
      inspectorLabel="Record"
    >
      <PaneBar>
        <Tabs label="Show" value={view} options={VIEWS} onChange={setView} />
        <Find label="Filter the activity" value={query} onChange={setQuery} />
        {days.length > 1 && (
          <Select label="Day" className="h-7 max-w-52" value={days.includes(day) ? day : ""} onChange={setDay} options={[{ id: "", label: "Every day" }, ...days.map((d) => ({ id: d, label: d }))]} />
        )}
      </PaneBar>
      <div className="min-h-0 flex-1 overflow-auto">
      {error && (
        <div className="px-6 py-3">
          <ErrorNote retry={reload}>{error}</ErrorNote>
        </div>
      )}
      {!data && !error && (
        <div className="px-6">
          <Loading />
        </div>
      )}
      {data && !rows.length && (
        <div className="px-6">
          {filtered ? (
            <Empty
              title="No match"
              action={
                <Button
                  onClick={() => {
                    setQuery("");
                    setDay("");
                  }}
                >
                  Clear the filter
                </Button>
              }
            >
              Nothing in the latest {all.length} entries fits this filter.
            </Empty>
          ) : (
            <Empty title="No activity yet">Entries appear as spaces trade and the copilot works.</Empty>
          )}
        </div>
      )}
      {shown.length > 0 && (
        <table className={table.root}>
          <thead className={table.head}>
            <tr>
              <th>Time</th>
              <th>Event</th>
              <th>Space</th>
              <th>Symbol</th>
              <th className="text-right">Quantity</th>
              <th className="text-right">Price</th>
              <th className="w-full">Why</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((row, i) => {
              const at = row.raw.timestamp;
              const id = keyOf(row);
              const here = dayOf(at);
              return (
                <Fragment key={`${id} ${i}`}>
                  {(i === 0 || dayOf(shown[i - 1].raw.timestamp) !== here) && (
                    <tr className="border-b border-line">
                      <th colSpan={7} scope="colgroup" className="px-6 pt-4 pb-1 text-left text-meta font-semibold text-soft">
                        {here}
                      </th>
                    </tr>
                  )}
                  <tr
                    aria-selected={row === chosen}
                    className={cn(table.row, "hover:bg-raised", row === chosen && table.selected)}
                    onClick={() => {
                      setPicked(id);
                      run("show-inspector");
                    }}
                  >
                    <td className="whitespace-nowrap">
                      <button type="button" title={exact(at)} onFocus={() => setPicked(id)} aria-label={`${timeOf(at)}, ${row.event}. Show the record`} className="text-muted">
                        {timeOf(at)}
                      </button>
                    </td>
                    <td className={cn("font-semibold whitespace-nowrap", row.mark === "warn" && "text-warn", row.mark === "down" && "text-down")}>
                      {row.event}
                      {row.approvedAt && (
                        <span title={`Passed the risk check at ${timeOf(row.approvedAt)}`}>
                          <Check className="ml-1 inline size-3.5 text-muted" aria-label="Passed the risk check" />
                        </span>
                      )}
                    </td>
                    <td className="max-w-48 truncate text-soft" title={row.space}>
                      {row.space}
                    </td>
                    <td>{row.symbol}</td>
                    <td className="text-right">{row.quantity}</td>
                    <td className="text-right">{row.price}</td>
                    <td className="max-w-0 truncate text-soft" title={row.why}>
                      {row.why}
                    </td>
                  </tr>
                </Fragment>
              );
            })}
          </tbody>
        </table>
      )}
      {rows.length > shown.length && (
        <div className="px-6 py-3">
          <Button small onClick={() => setCount(count + PAGE)}>
            Show {Math.min(PAGE, rows.length - shown.length)} more
          </Button>
        </div>
      )}
      {data && !filtered && data.total > LATEST && shown.length === rows.length && (
        <p className="px-6 py-3 text-muted">
          The latest {LATEST.toLocaleString("en-US")} of {data.total.toLocaleString("en-US")} entries. The rest are in the data folder.
        </p>
      )}
      </div>
    </Page>
  );
}
