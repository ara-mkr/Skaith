export function ChartPlaceholder() {
  return (
    <div className="flex h-[420px] flex-col items-center justify-center rounded border border-dashed border-[#363A45] bg-[#161A25] p-6 text-center">
      <div className="font-mono text-[11px] uppercase tracking-wider text-[#B2B5BE]">
        Chart Workspace
      </div>
      <p className="mt-2 max-w-md text-[12px] leading-relaxed text-[#787B86]">
        TradingView Lightweight Charts (Apache-2.0) canvas renderer with candlestick series,
        overlays, price levels, watchlist, and AI analyst sidebar.
      </p>
    </div>
  );
}
