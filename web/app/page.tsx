import { Suspense } from "react";
import { TradingChart } from "@/components/chart/TradingChart";
import { Loading } from "@/components/ui";

/** The desk: prices above, the account below. `/chart?symbol=` opens the same screen on another symbol. */
export default function DeskPage() {
  return (
    <Suspense fallback={<Loading />}>
      <TradingChart />
    </Suspense>
  );
}
