import { Suspense } from "react";
import { TradingChart } from "@/components/chart/TradingChart";

export default function ChartPage() {
  return (
    <Suspense
      fallback={
        <div className="flex h-full items-center justify-center bg-[#131722] font-mono text-[11px] text-[#787B86]">
          Loading chart terminal…
        </div>
      }
    >
      <TradingChart />
    </Suspense>
  );
}
