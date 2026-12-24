"use client";

import { useState } from "react";
import { Button, Field, Section, inputClass } from "@/components/ui";
import type { AppSettings } from "@/lib/api";
import type { Save } from "./save";

export function Security({ data, save }: { data: AppSettings; save: Save }) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  return (
    <Section title="Passcode" note="Needed to trade real money, to change real-money keys and to loosen limits. Five wrong tries lock it for 15 minutes.">
      <form
        className="max-w-80 space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          void save("/settings/passcode", { new: next, current }, "Passcode saved").then((ok) => {
            if (!ok) return;
            setCurrent("");
            setNext("");
          });
        }}
      >
        {data.passcode_set && (
          <Field label="Current passcode">
            <input type="password" autoComplete="off" className={inputClass} value={current} onChange={(e) => setCurrent(e.target.value)} />
          </Field>
        )}
        <Field label={data.passcode_set ? "New passcode" : "Choose a passcode"} hint="At least 8 characters">
          <input type="password" autoComplete="new-password" minLength={8} className={inputClass} value={next} onChange={(e) => setNext(e.target.value)} />
        </Field>
        <Button type="submit" disabled={next.length < 8 || (data.passcode_set && !current)} why={next.length < 8 ? "A passcode needs at least 8 characters" : "Type the current passcode too"}>
          {data.passcode_set ? "Change passcode" : "Set passcode"}
        </Button>
      </form>
    </Section>
  );
}
