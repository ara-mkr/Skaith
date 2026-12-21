"use client";

import { useMemo, useState } from "react";
import { Empty, ErrorNote, Loading, Page, Tabs, table } from "@/components/ui";
import type { AuditEvent } from "@/lib/api";
import { moment } from "@/lib/format";
import { useApi } from "@/lib/hooks";

const VIEWS = [
  { id: "all", label: "Everything" },
  { id: "order", label: "Orders" },
  { id: "risk", label: "Risk" },
  { id: "kill_switch", label: "Stops" },
  { id: "llm", label: "AI" },
  { id: "promotion", label: "Real money" },
] as const;

const hidden = new Set(["space", "prompt_sha256", "order_id", "client_order_id"]);

function describe(e: AuditEvent): string {
  return Object.entries(e.payload)
    .filter(([k, v]) => !hidden.has(k) && v !== null && v !== "" && typeof v !== "object")
    .slice(0, 7)
    .map(([k, v]) => `${k.replaceAll("_", " ")} ${typeof v === "number" ? Number(v.toFixed(4)) : String(v)}`)
    .join(", ");
}

export default function ActivityPage() {
  const [view, setView] = useState<(typeof VIEWS)[number]["id"]>("all");
  const { data, error, reload } = useApi<{ events: AuditEvent[] }>(`/audit${view === "all" ? "" : `?category=${view}`}`, 20_000);
  const rows = useMemo(() => data?.events ?? [], [data]);
  return (
    <Page title="Activity" actions={<Tabs label="Show" value={view} options={[...VIEWS]} onChange={setView} />}>
      <p className="mb-5 max-w-[72ch] text-soft">
        The permanent record of every decision, order, refusal and AI call. Entries are only ever added, never edited.
      </p>
      {error && <ErrorNote retry={reload}>{error}</ErrorNote>}
      {!data && !error && <Loading />}
      {data && !rows.length && <Empty title="Nothing here yet">Entries appear as spaces trade and the copilot works.</Empty>}
      {rows.length > 0 && (
        <div className={table.wrap}>
          <table className={table.root}>
            <thead className={table.head}>
              <tr>
                <th>When</th>
                <th>What</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((e, i) => (
                <tr key={i} className={`${table.row} align-top`}>
                  <td className="whitespace-nowrap text-muted">{moment(e.timestamp)}</td>
                  <td className="font-medium whitespace-nowrap first-letter:uppercase">{e.action.replaceAll("_", " ")}</td>
                  <td className="text-soft">{describe(e)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Page>
  );
}
