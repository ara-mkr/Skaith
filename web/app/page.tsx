import { ApiHealthPanel } from "@/components/ApiHealthPanel";

const PHASES = [
  { id: "0", name: "Scaffolding", status: "Active" },
  { id: "1", name: "Data layer (point-in-time DuckDB/Parquet)", status: "Pending" },
  { id: "2", name: "Event-driven backtesting engine", status: "Pending" },
  { id: "3", name: "Validation & anti-overfitting (DSR, PBO, holdout)", status: "Pending" },
  { id: "4", name: "Strategy library & ML meta-model", status: "Pending" },
  { id: "5", name: "BYO-key AI analyst layer", status: "Pending" },
  { id: "6", name: "Portfolio & deterministic risk engine", status: "Pending" },
  { id: "7", name: "Execution adapters & live loop", status: "Pending" },
  { id: "8", name: "Dashboard & Vela charts", status: "Pending" },
  { id: "9", name: "Promotion gate & deployment", status: "Pending" },
] as const;

export default function OverviewPage() {
  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div>
        <h1 className="text-lg font-semibold tracking-tight text-zinc-50">Overview</h1>
        <p className="mt-1 text-xs text-zinc-400">
          Phase 0 scaffold online. Default mode is paper; every order will pass the deterministic
          risk engine before reaching any broker.
        </p>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[
          { label: "Equity", value: "—" },
          { label: "Today P&L", value: "—" },
          { label: "Gross Exposure", value: "—" },
          { label: "Open Positions", value: "0" },
        ].map((metric) => (
          <div
            key={metric.label}
            className="rounded border border-[#23232a] bg-[#0f0f12] p-4"
          >
            <div className="text-[11px] uppercase tracking-wider text-zinc-500">
              {metric.label}
            </div>
            <div className="mt-1.5 font-mono text-xl font-semibold tabular-nums text-zinc-100">
              {metric.value}
            </div>
          </div>
        ))}
      </div>

      <ApiHealthPanel />

      <div className="rounded border border-[#23232a] bg-[#0f0f12]">
        <div className="border-b border-[#23232a] px-4 py-2.5 text-xs font-medium uppercase tracking-wider text-zinc-400">
          Build Roadmap
        </div>
        <div className="divide-y divide-[#23232a]">
          {PHASES.map((phase) => (
            <div
              key={phase.id}
              className="flex items-center justify-between px-4 py-2 text-xs"
            >
              <span className="font-mono text-zinc-300">
                Phase {phase.id} · {phase.name}
              </span>
              <span
                className={`rounded border px-2 py-0.5 font-mono text-[10px] ${
                  phase.status === "Active"
                    ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                    : "border-[#23232a] bg-zinc-900 text-zinc-500"
                }`}
              >
                {phase.status}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
