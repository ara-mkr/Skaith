"use client";

import { FanChart } from "@/components/charts";
import { Section } from "@/components/ui";
import type { AiSpace, Cycle } from "@/lib/api";
import { money, pct, pctChange } from "@/lib/format";

function odds(p: number): string {
  if (p < 0.001) return "under 1 in 1,000";
  if (p > 0.995) return "almost certain";
  return p >= 0.095 ? pct(p, 0) : `1 in ${Math.round(1 / p).toLocaleString("en-US")}`;
}

/** Simulated outcomes for the strategies it runs now. */
export function Outlook({ cycle, space }: { cycle: Cycle; space: AiSpace }) {
  const o = cycle.odds;
  if (!o) return null;
  const facts = [
    { label: "Reaches its floor within a year", value: odds(o.shut_down) },
    { label: "Ends the year with a loss", value: odds(o.lose_money) },
    { label: "Doubles at some point", value: odds(o.double) },
    { label: "Median outcome", value: pctChange(o.middle - 1) },
  ];
  return (
    <Section
      title="Simulated outcomes over one year"
      note={`4,000 possible years, built by reshuffling ${o.years_of_data} years of what these strategies would have earned. Half of the average gain is taken off, because history flatters. This is not a forecast.`}
    >
      <dl className="mb-4 flex flex-wrap gap-x-10 gap-y-3">
        {facts.map((f) => (
          <div key={f.label}>
            <dt className="text-body text-muted">{f.label}</dt>
            <dd className="type-wide mt-1 text-section font-semibold">{f.value}</dd>
          </div>
        ))}
      </dl>
      <div>
        <FanChart fan={o.fan} start={space.value} floor={space.floor_value} format={(v) => money(v, v >= 1000 ? 0 : 2)} />
      </div>
    </Section>
  );
}

