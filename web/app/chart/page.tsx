import { ChartPlaceholder } from "@/components/chart/ChartPlaceholder";

export default function ChartPage() {
  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div>
        <h1 className="text-lg font-semibold tracking-tight text-zinc-50">Chart</h1>
        <p className="mt-1 text-xs text-zinc-400">
          Live candles, overlays, AI sentiment timeline, and regime shading arrive in Phase 8.
        </p>
      </div>
      <ChartPlaceholder />
    </div>
  );
}
