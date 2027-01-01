"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Ago, Button, ErrorNote, Field, Loading, Section, SettingRow, Switch, buttonClass, inputClass } from "@/components/ui";
import { useToast } from "@/components/ToastProvider";
import { VoiceSetup } from "@/components/voice/VoiceBar";
import { put, type VoiceState } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { Row } from "./ConnectionRow";

interface Show {
  id: string;
  name: string;
  title: string;
  heard_at: string | null;
  problem: string;
}
interface View {
  sec: boolean;
  podcasts: { on: boolean; possible: boolean; now: string; minutes_today: number; minutes_limit: number; shows: Show[] };
}

/** The sources of the watcher that need something from the person first. */
export function Sources() {
  const toast = useToast();
  const { data, error, reload } = useApi<View>("/sources", 15_000);
  const [setup, setSetup] = useState(false);
  const voice = useApi<VoiceState>("/voice", setup ? 1_000 : 0);
  const [open, setOpen] = useState(false);
  const [email, setEmail] = useState("");
  const [wrong, setWrong] = useState("");
  const [busy, setBusy] = useState(false);

  const ready = voice.data?.status === "ready";
  useEffect(() => {
    if (ready) setSetup(false);
  }, [ready]);

  const saveEmail = async (value: string) => {
    setBusy(true);
    setWrong("");
    try {
      await put("/sources/sec", { email: value });
      await reload();
      setOpen(false);
      setEmail("");
      toast("good", value ? "Address saved" : "Address removed");
    } catch (e) {
      setWrong(e instanceof Error ? e.message : "Could not save");
    }
    setBusy(false);
  };
  const podcasts = async (on: boolean) => {
    if (on && !ready) return setSetup(true);
    try {
      await put("/sources/podcasts", { on });
      await reload();
    } catch (e) {
      toast("bad", "Not changed", e instanceof Error ? e.message : undefined);
    }
  };

  if (!data) return error ? <ErrorNote retry={reload}>{error}</ErrorNote> : <Loading />;
  const p = data.podcasts;
  return (
    <>
      <Section title="News sources" note="Most of what the watcher reads needs nothing from you. These do.">
        <ul className="border-t border-line">
          <Row
            name="SEC filings"
            note="Company news, new listings, large stakes and insiders buying. The SEC asks every program for an email address it can write to. It goes to the SEC and nobody else."
            on={data.sec}
            state={data.sec ? "Address saved" : "Needs an address"}
            actions={
              <>
                <Button
                  small
                  aria-expanded={open}
                  onClick={() => {
                    setOpen(!open);
                    setWrong("");
                  }}
                >
                  {open ? "Cancel" : data.sec ? "Replace…" : "Add address…"}
                </Button>
                {data.sec && !open && (
                  <Button small look="quiet" busy={busy} onClick={() => void saveEmail("")}>
                    Remove
                  </Button>
                )}
              </>
            }
          >
            {open && (
              <form
                className="space-y-3 pt-2 pb-3"
                noValidate
                onSubmit={(e) => {
                  e.preventDefault();
                  void saveEmail(email.trim());
                }}
              >
                <Field label="Email address for the SEC" error={wrong}>
                  <input type="email" autoFocus autoComplete="off" spellCheck={false} className={inputClass} value={email} onChange={(e) => setEmail(e.target.value)} />
                </Field>
                <Button type="submit" busy={busy} disabled={!email.trim()} why="Type an address first">
                  Save
                </Button>
              </form>
            )}
          </Row>
        </ul>
        <SettingRow name="Listen to a browser tab" note="Turns a live stream you are watching into text. Works in Chrome and Edge.">
          <Link href="/listen" className={buttonClass("plain", true)}>
            Open
          </Link>
        </SettingRow>
        <SettingRow
          name="Podcasts"
          note={
            p.possible
              ? `New episodes of ${p.shows.length} shows become text on this computer, up to ${p.minutes_limit / 60} hours of sound a day. That is about 200 MB and 20 minutes of work.`
              : "This version of the app cannot read podcasts."
          }
        >
          {p.possible && <Switch label="Podcasts" on={p.on} onChange={(on) => void podcasts(on)} />}
        </SettingRow>
      </Section>
      {p.on && (
        <Section title="Shows" note={p.now ? `Listening to ${p.now}` : `${p.minutes_today} of ${p.minutes_limit} minutes used today`}>
          <ul className="border-t border-line">
            {p.shows.map((s) => (
              <li key={s.id} className="flex items-baseline gap-4 border-b border-line py-1.5">
                <span className="w-72 shrink-0 truncate" title={s.name}>
                  {s.name}
                </span>
                <span className="min-w-0 flex-1 truncate text-soft" title={s.title}>
                  {s.problem ? <span className="text-warn">{s.problem}</span> : s.title || <span className="text-muted">No new episode yet</span>}
                </span>
                {s.heard_at && <Ago at={s.heard_at} className="shrink-0 text-muted" />}
              </li>
            ))}
          </ul>
        </Section>
      )}
      {setup && voice.data && <VoiceSetup state={voice.data} onClose={() => setSetup(false)} reload={voice.reload} />}
    </>
  );
}
