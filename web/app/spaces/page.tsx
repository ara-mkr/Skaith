"use client";

import Link from "next/link";
import { SpaceTable } from "@/components/SpaceTable";
import { Empty, ErrorNote, Loading, Page, Section, buttonClass } from "@/components/ui";
import type { SpaceRow } from "@/lib/api";
import { ago } from "@/lib/format";
import { useApi } from "@/lib/hooks";

interface Lesson {
  at: string;
  strategy: string;
  reason: string;
  decision: string;
  lesson: string;
}

export default function SpacesPage() {
  const { data, error, reload } = useApi<{ spaces: SpaceRow[] }>("/spaces", 15_000);
  const lessons = useApi<{ lessons: Lesson[] }>("/lessons");
  return (
    <Page
      title="Spaces"
      actions={
        <Link href="/research" className={buttonClass("primary")}>
          Choose a strategy to fund
        </Link>
      }
    >
      <p className="mb-5 max-w-[72ch] text-soft">
        Each space has its own money, one strategy and a loss limit. When a space hits its limit it sells everything and stops, and
        its losses are reviewed before it can trade again.
      </p>
      {error && <ErrorNote retry={reload}>{error}</ErrorNote>}
      {!data && !error && <Loading />}
      {data &&
        (data.spaces.length ? (
          <SpaceTable rows={data.spaces} />
        ) : (
          <Empty title="No spaces yet">Open any report in Research and press “Start a space”.</Empty>
        ))}
      {!!lessons.data?.lessons.length && (
        <Section title="What losses have taught" note="The copilot reads these before it suggests anything new.">
          <ul className="border-t border-line">
            {lessons.data.lessons.map((l) => (
              <li key={l.at} className="border-b border-line py-3">
                <p>{l.lesson}</p>
                <p className="text-[13px] text-muted">
                  {l.strategy}. {l.reason}. {ago(l.at)}
                </p>
              </li>
            ))}
          </ul>
        </Section>
      )}
    </Page>
  );
}
