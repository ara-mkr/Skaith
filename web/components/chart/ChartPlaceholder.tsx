export function ChartPlaceholder() {
  return (
    <div className="flex h-[420px] flex-col items-center justify-center rounded border border-dashed border-[#2c2c35] bg-[#0f0f12] p-6 text-center">
      <div className="font-mono text-xs uppercase tracking-wider text-zinc-400">
        Chart Workspace (Phase 8)
      </div>
      <p className="mt-2 max-w-md text-xs leading-relaxed text-zinc-500">
        Vela canvas renderer (Apache-2.0 core; no AGPL Pine addon) with candlestick series,
        order entry/exit overlays, signal strength, AI sentiment timeline, and regime shading.
      </p>
    </div>
  );
}
