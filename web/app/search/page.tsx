"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { LuckChart } from "@/components/charts";
import { ErrorNote, Loading, Page, Section, buttonClass, table } from "@/components/ui";
import type { Search } from "@/lib/api";
import { cn, pct, ratio } from "@/lib/format";
import { useApi } from "@/lib/hooks";

function Inner() {
  const id = useSearchParams().get("id");
  const { data, error, reload } = useApi<Search>(id ? `/research/searches/${id}` : null);
  if (!data)
    return <Page title="Search" back={{ href: "/research", label: "Research" }}>{error || !id ? <ErrorNote retry={reload}>{error || "No search was chosen."}</ErrorNote> : <Loading />}</Page>;
  return (
    <Page
      back={{ href: "/research", label: "Research" }}
      title={data.met_goal ? "Found a candidate" : "Nothing good enough yet"}
      actions={
        data.winner_run_id && (
          <Link className={buttonClass("primary", true)} href={`/report?id=${data.winner_run_id}`}>
            See the best one&apos;s report
          </Link>
        )
      }
    >
      <p className="max-w-[72ch] text-soft">{data.summary}</p>
      <Section
        title={`All ${data.attempts.length} ideas`}
        note="Each dot is one idea, placed by its Sharpe on the earlier data. Trying many ideas makes some look good by accident; the line shows how good."
      >
        <LuckChart sharpes={data.attempts.map((a) => a.sharpe)} luck={data.luck_sharpe} />
      </Section>
      <Section title="Ranking" note="Scored on the earlier period only. The later period was used once, to check the winner.">
        <div className={table.wrap}>
          <table className={table.root}>
            <thead className={table.head}>
              <tr>
                <th className="text-right">Rank</th>
                <th>Idea</th>
                <th className="text-right">Sharpe</th>
                <th className="text-right">Return a year</th>
                <th className="text-right">Worst fall</th>
              </tr>
            </thead>
            <tbody>
              {data.attempts.slice(0, 40).map((a) => (
                <tr key={a.fingerprint} className={cn(table.row, a.sharpe <= data.luck_sharpe && "text-muted")}>
                  <td className="text-right">{a.rank}</td>
                  <td>{a.name}</td>
                  <td className="text-right font-semibold">{ratio(a.sharpe)}</td>
                  <td className="text-right">{pct(a.cagr)}</td>
                  <td className={cn("text-right", !a.in_bounds && "text-down")}>{pct(a.max_drawdown)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-2 text-body text-muted">Greyed ideas score no better than luck would.</p>
      </Section>
    </Page>
  );
}

export default function SearchPage() {
  return (
    <Suspense fallback={<Loading />}>
      <Inner />
    </Suspense>
  );
}
