"use client";

import { useEffect, useState } from "react";
import { fetchHealth, getApiBaseUrl, type HealthResponse } from "@/lib/api";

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
        if (controller.signal.aborted) {
          return;
        }
        const message = err instanceof Error ? err.message : "Unable to reach API";
        setState({ kind: "error", message });
      });

    return () => controller.abort();
  }, []);

  if (state.kind === "loading") {
    return (
      <div className="rounded border border-[#23232a] bg-[#0f0f12] p-4">
        <div className="text-xs font-medium uppercase tracking-wider text-zinc-500">
          API Health
        </div>
        <p className="mt-2 font-mono text-xs text-zinc-400">
          Checking {getApiBaseUrl()}/health…
        </p>
      </div>
    );
  }

  if (state.kind === "error") {
    return (
      <div className="rounded border border-amber-500/30 bg-[#0f0f12] p-4">
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium uppercase tracking-wider text-zinc-400">
            API Health
          </span>
          <span className="rounded border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 font-mono text-[10px] font-semibold text-amber-300">
            OFFLINE
          </span>
        </div>
        <p className="mt-2 font-mono text-xs text-zinc-400">
          Could not reach {getApiBaseUrl()}/health ({state.message}). Start the API service with{" "}
          <code className="text-zinc-200">docker compose up</code>.
        </p>
      </div>
    );
  }

  const { data } = state;
  const enabledFeatures = Object.entries(data.features)
    .filter(([, enabled]) => enabled)
    .map(([name]) => name);

  return (
    <div className="rounded border border-[#23232a] bg-[#0f0f12] p-4">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium uppercase tracking-wider text-zinc-400">
          API Health
        </span>
        <span className="rounded border border-emerald-500/40 bg-emerald-500/10 px-2 py-0.5 font-mono text-[10px] font-semibold text-emerald-300">
          OK · v{data.version}
        </span>
      </div>

      <dl className="mt-3 grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
        <div>
          <dt className="text-zinc-500">Mode</dt>
          <dd className="mt-0.5 font-mono uppercase text-zinc-100">{data.mode}</dd>
        </div>
        <div>
          <dt className="text-zinc-500">Database</dt>
          <dd className="mt-0.5 font-mono text-zinc-100">
            {data.database.dialect} ({data.database.status})
          </dd>
        </div>
        <div>
          <dt className="text-zinc-500">Enabled Keys</dt>
          <dd className="mt-0.5 font-mono tabular-nums text-zinc-100">
            {enabledFeatures.length}
          </dd>
        </div>
        <div>
          <dt className="text-zinc-500">Endpoint</dt>
          <dd className="mt-0.5 truncate font-mono text-zinc-300">{getApiBaseUrl()}</dd>
        </div>
      </dl>

      <div className="mt-3 border-t border-[#23232a] pt-3">
        <div className="text-[10px] uppercase tracking-wider text-zinc-500">
          Integration Flags
        </div>
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          {Object.entries(data.features).map(([name, enabled]) => (
            <span
              key={name}
              className={`rounded border px-2 py-0.5 font-mono text-[10px] ${
                enabled
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                  : "border-[#23232a] bg-zinc-900 text-zinc-500"
              }`}
            >
              {name}: {enabled ? "on" : "off"}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}
