"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef } from "react";
import { useToast } from "@/components/ToastProvider";
import { api, type Overview } from "@/lib/api";
import { AWAY, whileAway } from "@/lib/away";
import { REFRESH_EVENT } from "@/lib/commands";
import { moneyChange } from "@/lib/format";

/** After the computer slept: fetch everything again, and say in one message what happened meanwhile. */
export function useAway(data: Overview | null) {
  const toast = useToast();
  const router = useRouter();
  const last = useRef(data);
  useEffect(() => {
    last.current = data;
  }, [data]);
  useEffect(() => {
    let look = Date.now();
    const timer = setInterval(async () => {
      const from = look;
      look = Date.now();
      const before = last.current;
      if (look - from < AWAY || !before) return;
      window.dispatchEvent(new Event(REFRESH_EVENT));
      try {
        const said = whileAway(from, before, await api<Overview>("/overview"), moneyChange);
        if (!said.length) return;
        const text = said.join(", ");
        toast("info", "While you were away", `${text[0].toUpperCase()}${text.slice(1)}.`, { stay: true, action: { label: "Activity", run: () => router.push("/activity") } });
      } catch {
        // The bar at the top already says when the engine does not answer.
      }
    }, 15_000);
    return () => clearInterval(timer);
  }, [toast, router]);
}
