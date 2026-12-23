"use client";

import Link from "next/link";
import { SpaceTable } from "@/components/SpaceTable";
import { Button, Empty, ErrorNote, Loading, Page, Section, buttonClass } from "@/components/ui";
import type { AiSpaceRow, SpaceRow } from "@/lib/api";
import { run } from "@/lib/commands";
import { ago, moment } from "@/lib/format";
import { useApi } from "@/lib/hooks";

interface Lesson {
  at: string;
  strategy: string;
  reason: string;
  decision: string;
  lesson: string;
}

export default function SpacesPage() {
  const own = useApi<{ spaces: SpaceRow[] }>("/spaces", 15_000);
  const ai = useApi<{ missions: AiSpaceRow[] }>("/missions", 8_000);
  const lessons = useApi<{ lessons: Lesson[] }>("/lessons");
  const error = own.error || ai.error;
  const ready = own.data && ai.data;
  const empty = ready && !own.data?.spaces.length && !ai.data?.missions.length;
  return (
    <Page
      title="Spaces"
      flush
      help="An AI space writes its own strategies, tests them and trades the ones that pass its checks. It closes permanently when its value falls to the floor you set. A strategy space runs one strategy that you choose, and stops at its loss limit."
      actions={
        <>
          <Link href="/research" className={buttonClass("plain", true)}>
            Choose a strategy
          </Link>
          <Button small look={empty ? "plain" : "primary"} onClick={() => run("new-space")}>
            New AI space…
          </Button>
        </>
      }
    >
      {error && (
        <div className="px-6 py-3">
          <ErrorNote
            retry={() => {
              void own.reload();
              void ai.reload();
            }}
          >
            {error}
          </ErrorNote>
        </div>
      )}
      {!ready && !error && (
        <div className="px-6">
          <Loading />
        </div>
      )}
      {empty && (
        <div className="px-6">
          <Empty
            title="No spaces yet"
            action={
              <Button look="primary" onClick={() => run("new-space")}>
                New AI space…
              </Button>
            }
          >
            Each space has its own money and its own loss limit.
          </Empty>
        </div>
      )}
      {ready && !empty && <SpaceTable rows={own.data?.spaces ?? []} aiRows={ai.data?.missions ?? []} />}
      {!!lessons.data?.lessons.length && (
        <Section title="Lessons from losses" note="The copilot reads these before it suggests anything new." className="border-t border-line px-6 py-5">
          <ul className="border-t border-line">
            {lessons.data.lessons.map((l) => (
              <li key={l.at} className="border-b border-line py-3">
                <p>{l.lesson}</p>
                <p className="text-muted">
                  {l.strategy}. {l.reason}. <span title={moment(l.at)}>{ago(l.at)}</span>
                </p>
              </li>
            ))}
          </ul>
        </Section>
      )}
    </Page>
  );
}
