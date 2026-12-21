"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { ChevronDown, ChevronRight, RefreshCw, Search } from "lucide-react";
import { fetchAudit, type AuditEvent } from "@/lib/api";
import { cn, fmtTimestamp } from "@/lib/format";

const CATEGORIES = ["all", "risk", "order", "kill_switch", "reconciliation", "llm", "promotion"];

export default function OrdersPage() {
  const [category, setCategory] = useState("all");
  const [query, setQuery] = useState("");
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [expanded, setExpanded] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    fetchAudit(category)
      .then((res) => {
        setEvents(res.events);
        setExpanded(null);
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [category]);

  useEffect(() => {
    load();
  }, [load]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return events;
    return events.filter(
      (ev) =>
        ev.action.toLowerCase().includes(q) ||
        ev.category.toLowerCase().includes(q) ||
        JSON.stringify(ev.payload).toLowerCase().includes(q)
    );
  }, [events, query]);

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[16px] font-semibold tracking-tight text-[#F0F3FA]">
            Orders &amp; Audit
          </h1>
          <p className="mt-0.5 text-[12px] text-[#787B86]">
            Append-only decision trail: signal → sizing → deterministic risk checks → broker reply.
          </p>
        </div>

        <button
          type="button"
          onClick={load}
          disabled={loading}
          className="hx-btn inline-flex h-8 items-center gap-1.5 rounded border border-[#363A45] bg-[#161A25] px-3 text-[12px] font-medium text-[#D1D4DC] hover:bg-[#1E222D] disabled:opacity-50"
        >
          <RefreshCw
            className={cn("h-3.5 w-3.5", loading && "animate-spin")}
            aria-hidden="true"
          />
          <span>Refresh</span>
        </button>
      </div>

      {/* Filter Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-[#2A2E39] bg-[#161A25] p-2">
        <div className="flex flex-wrap items-center gap-0.5">
          {CATEGORIES.map((cat) => (
            <button
              key={cat}
              type="button"
              onClick={() => setCategory(cat)}
              className={cn(
                "hx-btn rounded px-2.5 py-1 font-mono text-[10px] uppercase tracking-wider",
                category === cat
                  ? "bg-[#2A2E39] text-[#F0F3FA]"
                  : "text-[#787B86] hover:bg-[#1E222D] hover:text-[#D1D4DC]"
              )}
            >
              {cat.replace("_", " ")}
            </button>
          ))}
        </div>

        <div className="relative w-full sm:w-64">
          <Search
            className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#787B86]"
            aria-hidden="true"
          />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter action or payload…"
            aria-label="Filter audit events"
            className="hx-input h-7 w-full rounded border border-[#2A2E39] bg-[#131722] pl-8 pr-2.5 font-mono text-[11px] text-[#F0F3FA] placeholder-[#787B86] focus:border-[#2962FF]"
          />
        </div>
      </div>

      {/* Dense Blotter */}
      <section className="overflow-hidden rounded border border-[#2A2E39] bg-[#161A25]">
        <div className="overflow-x-auto">
          <table className="w-full text-left font-mono text-[11px]">
            <thead className="border-b border-[#2A2E39] bg-[#131722] text-[10px] uppercase tracking-wider text-[#787B86]">
              <tr>
                <th className="w-8 px-3 py-2" aria-label="Expand" />
                <th className="px-3 py-2 font-medium">Timestamp (UTC)</th>
                <th className="px-3 py-2 font-medium">Category</th>
                <th className="px-3 py-2 font-medium">Action</th>
                <th className="px-3 py-2 font-medium">Payload Preview</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#2A2E39]/60">
              {filtered.length === 0 ? (
                <tr>
                  <td
                    colSpan={5}
                    className="px-4 py-8 text-center font-sans text-[12px] text-[#787B86]"
                  >
                    No audit events match the current filter.
                  </td>
                </tr>
              ) : (
                filtered.map((ev, i) => {
                  const isOpen = expanded === i;
                  return (
                    <FragmentRow
                      key={`${ev.timestamp}-${i}`}
                      event={ev}
                      isOpen={isOpen}
                      onToggle={() => setExpanded(isOpen ? null : i)}
                    />
                  );
                })
              )}
            </tbody>
          </table>
        </div>
        <div className="border-t border-[#2A2E39] bg-[#131722] px-4 py-1.5 font-mono text-[10px] text-[#787B86]">
          Showing {filtered.length} of {events.length} events · Append-only JSONL ledger
        </div>
      </section>
    </div>
  );
}

function FragmentRow({
  event,
  isOpen,
  onToggle,
}: {
  event: AuditEvent;
  isOpen: boolean;
  onToggle: () => void;
}) {
  const catColor =
    event.category === "kill_switch"
      ? "text-[#F23645]"
      : event.category === "risk"
        ? "text-[#D97706]"
        : event.category === "promotion"
          ? "text-[#089981]"
          : "text-[#B2B5BE]";

  return (
    <>
      <tr
        tabIndex={0}
        aria-expanded={isOpen}
        onClick={onToggle}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            onToggle();
          }
        }}
        className="hx-row cursor-pointer hover:bg-[#1E222D]"
      >
        <td className="px-3 py-2 text-[#787B86]">
          {isOpen ? (
            <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
          )}
        </td>
        <td className="whitespace-nowrap px-3 py-2 tabular-nums text-[#787B86]">
          {fmtTimestamp(event.timestamp)}
        </td>
        <td className="px-3 py-2">
          <span
            className={cn(
              "rounded border border-[#2A2E39] bg-[#131722] px-1.5 py-0.5 text-[10px] uppercase",
              catColor
            )}
          >
            {event.category}
          </span>
        </td>
        <td className="whitespace-nowrap px-3 py-2 text-[#F0F3FA]">{event.action}</td>
        <td className="max-w-xl truncate px-3 py-2 text-[#787B86]">
          {JSON.stringify(event.payload)}
        </td>
      </tr>
      {isOpen && (
        <tr className="bg-[#131722]">
          <td colSpan={5} className="px-8 py-3">
            <pre className="overflow-x-auto font-mono text-[11px] leading-relaxed text-[#D1D4DC]">
              {JSON.stringify(event.payload, null, 2)}
            </pre>
          </td>
        </tr>
      )}
    </>
  );
}
