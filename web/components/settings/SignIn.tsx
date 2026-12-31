"use client";

import { useEffect, useState } from "react";
import { Button, Dialog, ErrorNote, Field, Menu, buttonClass, inputClass } from "@/components/ui";
import { post, type BrokerAccount } from "@/lib/api";
import { cn, money } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { Row } from "./ConnectionRow";
import type { Save } from "./save";

const TOKEN = { paper: "ALPACA_OAUTH_TOKEN", live: "ALPACA_LIVE_OAUTH_TOKEN" };

/** Sign in at Alpaca, on Alpaca's own page. Shows what is in the account once it is connected. */
export function SignIn({
  account,
  ready,
  signedIn,
  connected,
  reload,
  save,
}: {
  account: "paper" | "live";
  /** The Alpaca app ID and secret are there. */
  ready: boolean;
  signedIn: boolean;
  /** By signing in or by keys. */
  connected: boolean;
  reload: () => Promise<void>;
  save: Save;
}) {
  const live = account === "live";
  const [open, setOpen] = useState(false);
  const [url, setUrl] = useState("");
  const [waiting, setWaiting] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  // The query only makes a new sign-in ask again. The engine ignores it.
  const { data } = useApi<BrokerAccount>(connected ? `/broker/${account}/account?signed=${signedIn}` : null);

  const close = () => {
    setOpen(false);
    setUrl("");
    setWaiting(false);
    setCode("");
    setProblem("");
  };
  const begin = async () => {
    setBusy(true);
    setProblem("");
    try {
      setUrl((await post<{ url: string }>(`/broker/${account}/login`, { passcode: code })).url);
      setCode("");
    } catch (e) {
      setProblem(e instanceof Error ? e.message : "Could not start the sign-in");
    }
    setBusy(false);
  };

  // The approval happens in the browser, so look for the result while it is awaited.
  useEffect(() => {
    if (!waiting || signedIn) return;
    const timer = setInterval(() => void reload(), 2000);
    return () => clearInterval(timer);
  }, [waiting, signedIn, reload]);
  useEffect(() => {
    if (signedIn) close();
  }, [signedIn]);

  const holds = data?.equity != null && data.cash != null ? `${money(data.equity)} in the account, ${money(data.cash)} of it in cash` : "";
  const trouble = data?.blocked ? "Alpaca has blocked trading on this account" : (data?.message ?? "");

  return (
    <Row
      name={live ? "Alpaca real-money account" : "Alpaca paper account"}
      note={trouble || holds || undefined}
      on={connected}
      doubt={!!trouble}
      state={signedIn ? "Signed in" : connected ? "Connected with keys" : "Not connected"}
      actions={
        signedIn ? (
          <Menu label={`More for the ${account} account`} items={[{ label: "Sign out…", destructive: true, onSelect: () => setLeaving(true) }]} />
        ) : (
          <Button
            small
            aria-expanded={open}
            disabled={!ready}
            why="Add your Alpaca app below first"
            onClick={() => {
              if (open) return close();
              setOpen(true);
              if (!live) void begin();
            }}
          >
            {open ? "Cancel" : "Sign in…"}
          </Button>
        )
      }
    >
      {open && (
        <div className="space-y-3 pt-2 pb-3">
          <ErrorNote>{problem}</ErrorNote>
          {url ? (
            <>
              <p className="text-soft">Alpaca asks for your password on its own page. Skaith never sees it, and cannot move money out.</p>
              <a href={url} target="_blank" rel="noreferrer" className={cn(buttonClass("primary"), "w-fit")} onClick={() => setWaiting(true)}>
                Continue at Alpaca
              </a>
              {waiting && (
                <p role="status" className="text-muted">
                  Waiting for you to approve it in your browser
                </p>
              )}
            </>
          ) : (
            live && (
              <form
                className="space-y-3"
                onSubmit={(e) => {
                  e.preventDefault();
                  void begin();
                }}
              >
                <Field label="Passcode">
                  <input type="password" autoComplete="off" autoFocus className={inputClass} value={code} onChange={(e) => setCode(e.target.value)} />
                </Field>
                <Button type="submit" busy={busy} disabled={!code} why="Type your passcode first">
                  Next
                </Button>
              </form>
            )
          )}
        </div>
      )}
      {leaving && (
        <Dialog title={`Sign out of the Alpaca ${live ? "real-money" : "paper"} account?`} onClose={() => setLeaving(false)}>
          <p className="text-soft">
            Spaces that trade there can no longer buy or sell, unless keys for the account are saved too. What they hold stays at Alpaca. To
            withdraw the permission itself, remove Skaith from the connected apps at Alpaca.
          </p>
          {live && (
            <div className="mt-4">
              <Field label="Passcode">
                <input type="password" autoComplete="off" className={inputClass} value={code} onChange={(e) => setCode(e.target.value)} />
              </Field>
            </div>
          )}
          <div className="mt-6 flex justify-end gap-2">
            <Button look="quiet" onClick={() => setLeaving(false)}>
              Cancel
            </Button>
            <Button
              look="destroy"
              disabled={live && !code}
              why="Type your passcode first"
              onClick={() =>
                void save("/settings/keys", { key: TOKEN[account], value: "", passcode: code }, "Signed out").then((ok) => {
                  setCode("");
                  if (ok) setLeaving(false);
                })
              }
            >
              Sign out
            </Button>
          </div>
        </Dialog>
      )}
    </Row>
  );
}
