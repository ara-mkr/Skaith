"use client";

import { Check } from "lucide-react";
import { Fragment, useMemo, useState } from "react";
import { Empty, ErrorNote, Loading, Page, Tabs, table } from "@/components/ui";
import { entries } from "@/lib/activity";
import type { AuditEvent } from "@/lib/api";
import { cn } from "@/lib/format";
import { useApi } from "@/lib/hooks";

const VIEWS = [
  { id: "all", label: "Everything" },
  { id: "order", label: "Orders" },
  { id: "risk", label: "Risk" },
  { id: "kill_switch", label: "Stops" },
  { id: "llm", label: "AI" },
  { id: "promotion", label: "Real money" },
] as const;

const dayOf = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });
const timeOf = (iso: string) => new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });

export default function ActivityPage() {
  const [view, setView] = useState<(typeof VIEWS)[number]["id"]>("all");
  const [open, setOpen] = useState("");
  const { data, error, reload } = useApi<{ events: AuditEvent[] }>(`/audit${view === "all" ? "" : `?category=${view}`}`, 20_000);
  // Approvals are folded into their fills, so they are needed even when only orders are shown.
  const risk = useApi<{ events: AuditEvent[] }>("/audit?category=risk", 20_000);
  const rows = useMemo(() => entries(data?.events ?? [], risk.data?.events ?? []), [data, risk.data]);

  return (
    <Page
      title="Activity"
      help="The permanent record of every decision, order, refusal and AI call. Entries are only ever added, never edited."
      views={<Tabs label="Show" value={view} options={[...VIEWS]} onChange={setView} />}
      flush
    >
      {!rows.length && (
        <div className="px-6 py-5">
          {error && <ErrorNote retry={reload}>{error}</ErrorNote>}
          {!data && !error && <Loading />}
          {data && <Empty title="Nothing here yet">Entries appear as spaces trade and the copilot works.</Empty>}
        </div>
      )}
      {rows.length > 0 && (
        <>
          {error && (
            <div className="p-3">
              <ErrorNote retry={reload}>{error}</ErrorNote>
            </div>
          )}
          <table className={table.root}>
            <thead className={table.head}>
              <tr>
                <th>Time</th>
                <th>Event</th>
                <th>Space</th>
                <th>Symbol</th>
                <th className="text-right">Quantity</th>
                <th className="text-right">Price</th>
                <th>Why</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row, i) => {
                const at = row.raw.timestamp;
                const id = `${at} ${row.raw.action} ${String(row.raw.payload.client_order_id ?? row.raw.payload.space ?? "")} ${row.symbol}`;
                const day = dayOf(at);
                return (
                  <Fragment key={id}>
                    {(i === 0 || dayOf(rows[i - 1].raw.timestamp) !== day) && (
                      <tr className="border-b border-line">
                        <th colSpan={7} scope="colgroup" className="px-6 pt-4 pb-1 text-left text-meta font-semibold text-soft">
                          {day}
                        </th>
                      </tr>
                    )}
                    <tr className={cn(table.row, "hover:bg-raised")} onClick={() => setOpen(open === id ? "" : id)}>
                      <td className="whitespace-nowrap">
                        <button type="button" aria-expanded={open === id} aria-label={`${timeOf(at)}, show the full record`} className="text-muted">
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
                      <td className="whitespace-nowrap text-soft">{row.space}</td>
                      <td>{row.symbol}</td>
                      <td className="text-right">{row.quantity}</td>
                      <td className="text-right">{row.price}</td>
                      <td className="w-full min-w-48 text-soft">{row.why}</td>
                    </tr>
                    {open === id && (
                      <tr className="border-b border-line bg-ground">
                        <td colSpan={7} className="px-6 py-2">
                          <pre className="text-meta whitespace-pre-wrap break-all text-soft select-text">
                            {JSON.stringify(row.raw, null, 2)}
                          </pre>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </>
      )}
    </Page>
  );
}
