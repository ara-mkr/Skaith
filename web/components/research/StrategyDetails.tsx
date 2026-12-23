"use client";

import Link from "next/link";
import { Rules } from "@/components/Rules";
import { Ago, Block, Button, Facts, GradeMark } from "@/components/ui";
import type { CatalogItem } from "@/lib/api";
import { pct, ratio } from "@/lib/format";
import { Sealed } from "./Sealed";

/** The chosen strategy in full: the idea and who published it, what the last test found, and its rules. */
export function StrategyDetails({ item, busy, onTest, onEdit }: { item: CatalogItem; busy: boolean; onTest: () => void; onEdit: () => void }) {
  const r = item.latest_run;
  return (
    <>
      <Block title={item.spec.name}>
        <p className="text-soft">{item.spec.thesis}</p>
        <div className="mt-3 flex gap-2">
          <Button small onClick={onTest} disabled={busy} title={busy ? "A test is already running" : "Test it on real prices  ↩"}>
            {r ? "Test again" : "Test"}
          </Button>
          <Button small look="quiet" onClick={onEdit} disabled={busy} title={busy ? "A test is already running" : "Edit a copy…  ⌘D"}>
            Edit a copy…
          </Button>
        </div>
      </Block>
      {r && (
        <Block
          title="Latest report"
          actions={
            <Link href={`/report?id=${r.id}`} className="text-soft hover:text-ink hover:underline">
              Open
            </Link>
          }
        >
          <GradeMark grade={r.grade} className="mb-2" />
          <Facts
            rows={[
              ["Checks passed", `${r.checks_passed} of ${r.checks_total}`],
              ["Sharpe", ratio(r.sharpe)],
              [`Sharpe of ${r.benchmark}`, ratio(r.benchmark_sharpe)],
              ["Return a year", pct(r.cagr)],
              ["Worst fall", pct(r.max_drawdown)],
              ["Latest data", <Sealed key="sealed" holdout={r.holdout} />],
              ["Tested", <Ago key="tested" at={r.created_at} />],
            ]}
          />
        </Block>
      )}
      <Block title="Rules">
        <Rules rules={item.rules} />
      </Block>
    </>
  );
}
