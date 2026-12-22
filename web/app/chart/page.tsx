import { Suspense } from "react";
import { TradingChart } from "@/components/chart/TradingChart";
import { Loading } from "@/components/ui";

export default function ChartPage() {
  return (
    <Suspense fallback={<Loading />}>
      <TradingChart />
    </Suspense>
  );
}
