import { Suspense } from "react";
import { TradeDesk } from "@/components/trade/TradeDesk";
import { Loading } from "@/components/ui";

export default function TradePage() {
  return (
    <Suspense fallback={<Loading />}>
      <TradeDesk />
    </Suspense>
  );
}
