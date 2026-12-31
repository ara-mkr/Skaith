"use client";

import Link from "next/link";
import { Section } from "@/components/ui";
import type { AppSettings } from "@/lib/api";
import { KeyConnection } from "./ConnectionRow";
import { SignIn } from "./SignIn";
import type { Save } from "./save";

const LINK = "underline underline-offset-2 hover:text-ink";

export function Broker({ data, save, reload }: { data: AppSettings; save: Save; reload: () => Promise<void> }) {
  const keys = data.encrypted_keys;
  const signIn = { ready: data.features.alpaca_login, reload, save };
  return (
    <>
      <Section title="Paper trading" note="Pretend money, in your own Alpaca account.">
        <ul className="border-t border-line">
          <SignIn account="paper" signedIn={!!keys.ALPACA_OAUTH_TOKEN} connected={data.features.alpaca_broker} {...signIn} />
          <KeyConnection
            name="Paper keys"
            note="Another way to connect. Alpaca's prices and news need them too."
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
      <Section title="Real money" note="A space also has to pass every check and 30 days of paper trading first.">
        <ul className="border-t border-line">
          <li className="flex min-h-12 items-center justify-between gap-4 border-b border-line py-2">
            <span>
              <span className="block font-semibold">Real-money mode</span>
              {data.mode !== "live" && <span className="block text-muted">To turn it on, set HELIX_MODE=live in the settings file and restart</span>}
            </span>
            <span className={data.mode === "live" ? "dot text-warn [--dot:var(--warn)]" : "text-muted"}>{data.mode === "live" ? "On" : "Off"}</span>
          </li>
          {data.passcode_set ? (
            <>
              <SignIn account="live" signedIn={!!keys.ALPACA_LIVE_OAUTH_TOKEN} connected={data.features.alpaca_live} {...signIn} />
              <KeyConnection
                name="Real-money keys"
                note="Another way to connect"
                keys={[
                  { name: "ALPACA_LIVE_API_KEY", label: "Key" },
                  { name: "ALPACA_LIVE_SECRET_KEY", label: "Secret" },
                ]}
                saved={!!keys.ALPACA_LIVE_API_KEY && !!keys.ALPACA_LIVE_SECRET_KEY}
                ending={data.key_endings.ALPACA_LIVE_API_KEY}
                save={save}
                passcode
              />
            </>
          ) : (
            <li className="border-b border-line py-3 text-soft">
              <Link href="/settings?pane=security" className={LINK}>
                Set a passcode
              </Link>{" "}
              to connect a real-money account.
            </li>
          )}
          <li className="py-3 text-soft">
            <a href="https://app.alpaca.markets/" target="_blank" rel="noreferrer" className={LINK}>
              Add or withdraw money at Alpaca
            </a>
            . It stays there. Never enter bank or card details in Skaith.
          </li>
        </ul>
      </Section>
      <Section title="Alpaca app" note="Signing in needs an app of your own at Alpaca. Alpaca reviews it before it works.">
        <ul className="border-t border-line">
          <KeyConnection
            name="App ID and secret"
            note={
              <>
                Register it at{" "}
                <a href="https://app.alpaca.markets/connect" target="_blank" rel="noreferrer" className={LINK}>
                  Alpaca Connect
                </a>{" "}
                with this redirect address: <span className="break-all text-soft select-text">{data.broker_callback}</span>
              </>
            }
            keys={[
              { name: "ALPACA_OAUTH_CLIENT_ID", label: "App ID" },
              { name: "ALPACA_OAUTH_CLIENT_SECRET", label: "App secret" },
            ]}
            saved={!!keys.ALPACA_OAUTH_CLIENT_ID && !!keys.ALPACA_OAUTH_CLIENT_SECRET}
            outside={data.features.alpaca_login}
            ending={data.key_endings.ALPACA_OAUTH_CLIENT_ID}
            save={save}
          />
        </ul>
      </Section>
    </>
  );
}
