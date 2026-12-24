"use client";

import { Facts, Section } from "@/components/ui";
import { CHANGES } from "@/lib/changes";
import type { AppSettings, Overview } from "@/lib/api";
import { useApi } from "@/lib/hooks";

export function Data({ data }: { data: AppSettings }) {
  return (
    <Section title="On this computer" note="Prices, reports, spaces and conversations are all kept here. Keys are encrypted, and only their last four characters are ever shown.">
      <Facts
        rows={[
          ["Folder", <span key="dir" className="break-all select-text">{data.data_dir}</span>],
          ["Price histories", data.price_files],
        ]}
      />
    </Section>
  );
}

export function About() {
  const { data } = useApi<Overview>("/overview");
  return (
    <Section title="Skaith">
      <Facts
        rows={[
          ["Version", data?.version ?? ""],
          [
            "Charts",
            <a key="tv" href="https://www.tradingview.com/" target="_blank" rel="noreferrer" className="underline underline-offset-2 hover:text-ink">
              TradingView Lightweight Charts
            </a>,
          ],
          [
            "Source",
            <a key="src" href="https://github.com/ara-mkr/Skaith" target="_blank" rel="noreferrer" className="underline underline-offset-2 hover:text-ink">
              github.com/ara-mkr/Skaith
            </a>,
          ],
        ]}
      />
      {data && CHANGES[data.version] && (
        <>
          <h3 className="mt-6 mb-2 font-semibold">What changed in this version</h3>
          <ul className="list-disc space-y-1 pl-4 text-soft">
            {CHANGES[data.version].map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </>
      )}
    </Section>
  );
}
