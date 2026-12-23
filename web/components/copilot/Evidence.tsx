"use client";

import Link from "next/link";
import { GrowthChart } from "@/components/report/GrowthChart";
import { StatRows } from "@/components/report/StatRows";
import { Rules } from "@/components/Rules";
import { Block, ErrorNote, GradeMark, Loading, PassMark, buttonClass } from "@/components/ui";
import type { Report } from "@/lib/api";
import { useApi } from "@/lib/hooks";

/** The test behind an answer, beside the conversation. */
export function Evidence({ id }: { id: string }) {
  const { data, error, reload } = useApi<Report>(`/research/runs/${id}`);
  if (!data)
    return (
      <div className="px-4 py-3">{error ? <ErrorNote retry={reload}>{error}</ErrorNote> : <Loading shape="report" label="Opening the report" />}</div>
    );
  const failed = data.checks.filter((c) => !c.passed);
  return (
    <>
      <Block title={data.spec.name}>
        <GradeMark grade={data.verdict.grade} />
        <p className="mt-2 text-soft">
          {data.checks.length - failed.length} of {data.checks.length} checks passed
        </p>
        <ul className="mt-1">
          {failed.map((c) => (
            <li key={c.id} className="flex items-start gap-2 py-0.5">
              <PassMark passed={false} critical={c.critical} />
              <span className="flex-1">{c.label}</span>
            </li>
          ))}
        </ul>
        <Link href={`/report?id=${id}`} className={`${buttonClass("plain", true)} mt-3`}>
          Open the full report
        </Link>
      </Block>
      <Block title="Against the benchmark">
        <StatRows mine={data.strategy} other={data.benchmark} benchmark={data.spec.benchmark} />
      </Block>
      <Block>
        <GrowthChart report={data} small />
      </Block>
      <Block title="Rules">
        <Rules rules={data.rules} />
      </Block>
    </>
  );
}
