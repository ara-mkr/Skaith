import { Lock } from "lucide-react";
import type { RunRow } from "@/lib/api";

/** Whether the hidden last fifth of the data has been opened, and how the strategy did on it. */
export function Sealed({ holdout }: { holdout: RunRow["holdout"] }) {
  if (holdout === null)
    return (
      <span className="inline-flex items-center gap-1.5 text-soft">
        <Lock className="size-3 text-muted" aria-hidden />
        Sealed
      </span>
    );
  return <span className={holdout ? "dot text-soft [--dot:var(--up)]" : "dot text-soft [--dot:var(--down)]"}>{holdout ? "Held up" : "Failed"}</span>;
}
