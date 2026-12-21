import { TradingChart } from "@/components/chart/TradingChart";

export default function ChartPage() {
  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div>
        <h1 className="text-lg font-semibold tracking-tight text-zinc-50">Chart</h1>
        <p className="mt-1 text-xs text-zinc-400">
          Interactive canvas chart supporting up to 100,000 bars with volume, SMA, entry/exit
          markers, AI sentiment overlay, and live WebSocket status.
        </p>
      </div>
      <TradingChart />
    </div>
  );
}
