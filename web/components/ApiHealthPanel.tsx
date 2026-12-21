"use client";

import { useEffect, useState } from "react";
import { fetchHealth, getApiBaseUrl, type HealthResponse } from "@/lib/api";
import { cn } from "@/lib/format";

type HealthState =
  | { kind: "loading" }
  | { kind: "ok"; data: HealthResponse }
  | { kind: "error"; message: string };

export function ApiHealthPanel() {
  const [state, setState] = useState<HealthState>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    fetchHealth(controller.signal)
      .then((data) => setState({ kind: "ok", data }))
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        const message = err instanceof Error ? err.message : "Unable to reach API";
        setState({ kind: "error", message });
      });
    return () => controller.abort();
  }, []);

  if (state.kind === "loading") {
    return (
      <section className="rounded border border-[#2A2E39] bg-[#161A25] px-4 py-3">
        <div className="flex items-center justify-between">
          <h2 className="text-[11px] font-semibold uppercase tracking-wider text-[#787B86]">
            System Status
          </h2>
          <span className="font-mono text-[10px] text-[#787B86]">Checking…</span>
        </div>
      </section>
    );
  }

  if (state.kind === "error") {
    return (
      <section className="rounded border border-[#2A2E39] bg-[#161A25] px-4 py-3">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-[11px] font-semibold uppercase tracking-wider text-[#787B86]">
            System Status
          </h2>
          <span className="font-mono text-[10px] font-semibold text-[#F23645]">
            API OFFLINE
          </span>
        </div>
        <p className="mt-1.5 font-mono text-[11px] text-[#787B86]">
          Cannot reach {getApiBaseUrl()}/health ({state.message}). Start backend via{" "}
          <code className="text-[#D1D4DC]">docker compose up</code>.
        </p>
      </section>
    );
  }

  const { data } = state;
  const featureEntries = Object.entries(data.features);
  const enabledCount = featureEntries.filter(([, on]) => on).length;

  return (
    <section className="rounded border border-[#2A2E39] bg-[#161A25]">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#2A2E39] px-4 py-2.5">
        <h2 className="text-[11px] font-semibold uppercase tracking-wider text-[#B2B5BE]">
          System &amp; Integrations
        </h2>
        <div className="flex items-center gap-3 font-mono text-[11px] tabular-nums">
          <span className="inline-flex items-center gap-1.5 text-[#D1D4DC]">
            <span className="h-1.5 w-1.5 rounded-full bg-[#089981]" aria-hidden="true" />
            v{data.version}
          </span>
          <span className="text-[#787B86]">
            DB: <span className="text-[#D1D4DC]">{data.database.dialect}</span>
          </span>
          <span className="text-[#787B86]">
            Keys: <span className="text-[#D1D4DC]">{enabledCount}/{featureEntries.length}</span>
          </span>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 px-4 py-2.5">
        {featureEntries.map(([name, enabled]) => (
          <div key={name} className="flex items-center gap-1.5 font-mono text-[11px]">
            <span
              className={cn(
                "h-1.5 w-1.5 rounded-full",
                enabled ? "bg-[#089981]" : "bg-[#363A45]"
              )}
              aria-hidden="true"
            />
            <span className={enabled ? "text-[#D1D4DC]" : "text-[#787B86]"}>{name}</span>
          </div>
        ))}
      </div>
    </section>
  );
}
