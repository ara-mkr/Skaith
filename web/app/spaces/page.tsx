"use client";

import Link from "next/link";
import { useState } from "react";
import { AiSpaceCards, NewAiSpace } from "@/components/ai-spaces";
import { SpaceTable } from "@/components/SpaceTable";
import { Button, ErrorNote, Loading, Page, Section, buttonClass } from "@/components/ui";
import type { AiSpaceRow, SpaceRow } from "@/lib/api";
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
  const pots = useApi<{ missions: AiSpaceRow[] }>("/missions", 8_000);
  const [adding, setAdding] = useState(false);
  const lessons = useApi<{ lessons: Lesson[] }>("/lessons");
  return (
    <Page
      title="Spaces"
      actions={
        <Button look={pots.data?.missions.length ? "primary" : "plain"} onClick={() => setAdding(true)}>
          Give an AI some money
        </Button>
      }
    >
      <p className="mb-5 max-w-[72ch] text-soft">
        An AI space gets a small amount of money and one job: grow it. It writes its own strategies, tests them and trades the ones that
        hold up. When it is down to its floor it is shut down for good.
      </p>
      {error && <ErrorNote retry={reload}>{error}</ErrorNote>}
      {!data && !error && <Loading />}
      {pots.data &&
        (pots.data.missions.length ? (
          <AiSpaceCards rows={pots.data.missions} />
        ) : (
          <div className="rounded-lg border border-line px-6 py-10">
            <p className="type-wide text-section font-semibold">No AI has any money yet</p>
            <p className="mt-1 max-w-[60ch] text-soft">Start one with $100 and watch it work. Start several with different models to see which one is better at this.</p>
            <Button look="primary" className="mt-4" onClick={() => setAdding(true)}>
              Give an AI some money
            </Button>
          </div>
        ))}
      {data && (
        <Section
          title="Strategies you run yourself"
          note="One strategy, its own money and a loss limit. When it hits the limit it sells everything, and its losses are reviewed before it can trade again."
          actions={
            <Link href="/research" className={buttonClass("plain", true)}>
              Choose a strategy
            </Link>
          }
        >
          {data.spaces.length ? <SpaceTable rows={data.spaces} /> : <p className="text-soft">None yet. Open any report in Research and press “Start a space”.</p>}
        </Section>
      )}
      {adding && <NewAiSpace onClose={() => setAdding(false)} />}
      {!!lessons.data?.lessons.length && (
        <Section title="What losses have taught" note="The copilot reads these before it suggests anything new.">
          <ul className="border-t border-line">
            {lessons.data.lessons.map((l) => (
              <li key={l.at} className="border-b border-line py-3">
                <p>{l.lesson}</p>
                <p className="text-body text-muted">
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
