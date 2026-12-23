"use client";

import Link from "next/link";
import { Section } from "@/components/ui";
import type { AppSettings } from "@/lib/api";
import { KeyConnection } from "./ConnectionRow";
import type { Save } from "./save";

export function Broker({ data, save }: { data: AppSettings; save: Save }) {
  const keys = data.encrypted_keys;
  return (
    <>
      <Section title="Paper trading" note="Make the keys at alpaca.markets. Never enter bank or card details here. Your money stays at the broker.">
        <ul className="border-t border-line">
          <KeyConnection
            name="Alpaca paper account"
            keys={[
              { name: "ALPACA_API_KEY", label: "Key" },
              { name: "ALPACA_SECRET_KEY", label: "Secret" },
            ]}
            saved={!!keys.ALPACA_API_KEY && !!keys.ALPACA_SECRET_KEY}
            ending={data.key_endings.ALPACA_API_KEY}
            test="alpaca"
            save={save}
          />
        </ul>
      </Section>
      <Section title="Real money" note="An AI space needs your consent each time. A single strategy also has to pass every check and 30 days of paper trading first.">
        <ul className="border-t border-line">
          <li className="flex min-h-12 items-center justify-between gap-4 border-b border-line py-2">
            <span>
              <span className="block font-semibold">Real-money mode</span>
              {data.mode !== "live" && <span className="block text-muted">To turn it on, set HELIX_MODE=live in the settings file and restart</span>}
            </span>
            <span className={data.mode === "live" ? "dot text-warn [--dot:var(--warn)]" : "text-muted"}>{data.mode === "live" ? "On" : "Off"}</span>
          </li>
          {data.passcode_set ? (
            <KeyConnection
              name="Alpaca real-money account"
              keys={[
                { name: "ALPACA_LIVE_API_KEY", label: "Key" },
                { name: "ALPACA_LIVE_SECRET_KEY", label: "Secret" },
              ]}
              saved={!!keys.ALPACA_LIVE_API_KEY && !!keys.ALPACA_LIVE_SECRET_KEY}
              ending={data.key_endings.ALPACA_LIVE_API_KEY}
              save={save}
              passcode
            />
          ) : (
            <li className="py-3 text-soft">
              <Link href="/settings?pane=security" className="underline underline-offset-2 hover:text-ink">
                Set a passcode
              </Link>{" "}
              to add real-money keys.
            </li>
          )}
        </ul>
      </Section>
    </>
  );
}
