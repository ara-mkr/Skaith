"use client";

import { useEffect, useState } from "react";
import { fetchAudit, type AuditEvent } from "@/lib/api";

const CATEGORIES = ["all", "risk", "order", "kill_switch", "reconciliation", "llm", "promotion"];

export default function OrdersPage() {
  const [category, setCategory] = useState("all");
  const [events, setEvents] = useState<AuditEvent[]>([]);

  useEffect(() => {
    fetchAudit(category)
      .then((res) => setEvents(res.events))
      .catch(() => {});
  }, [category]);

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold tracking-tight text-zinc-50">Orders &amp; Audit</h1>
          <p className="mt-1 text-xs text-zinc-400">
            Append-only decision trail: signal → sizing → risk checks → broker reply.
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {CATEGORIES.map((cat) => (
            <button
              key={cat}
              type="button"
              onClick={() => setCategory(cat)}
              className={`rounded border px-2.5 py-1 font-mono text-[10px] uppercase ${
                category === cat
                  ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-200"
                  : "border-[#23232a] text-zinc-400 hover:text-zinc-200"
              }`}
            >
              {cat}
            </button>
          ))}
        </div>
      </div>

      <div className="overflow-x-auto rounded border border-[#23232a] bg-[#0f0f12]">
        <table className="w-full text-left font-mono text-xs">
          <thead className="border-b border-[#23232a] text-[10px] uppercase text-zinc-500">
            <tr>
              <th className="px-4 py-2.5">Timestamp</th>
              <th className="px-4 py-2.5">Category</th>
              <th className="px-4 py-2.5">Action</th>
              <th className="px-4 py-2.5">Payload</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#23232a]">
            {events.length === 0 ? (
              <tr>
                <td colSpan={4} className="px-4 py-6 text-center text-zinc-500">
                  No audit events matching filter.
                </td>
              </tr>
            ) : (
              events.map((ev, i) => (
                <tr key={`${ev.timestamp}-${i}`} className="hover:bg-zinc-900/50">
                  <td className="whitespace-nowrap px-4 py-2 text-[11px] text-zinc-400">
                    {ev.timestamp}
                  </td>
                  <td className="px-4 py-2">
                    <span className="rounded border border-[#2c2c35] bg-zinc-900 px-1.5 py-0.5 text-[10px] text-zinc-300">
                      {ev.category}
                    </span>
                  </td>
                  <td className="px-4 py-2 text-zinc-200">{ev.action}</td>
                  <td className="max-w-lg truncate px-4 py-2 text-[11px] text-zinc-400">
                    {JSON.stringify(ev.payload)}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
