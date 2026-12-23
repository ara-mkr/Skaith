"use client";

import Link from "next/link";
import { ErrorNote, Field, Loading, PassMark, inputClass } from "@/components/ui";
import type { AiSpaceMoney } from "@/lib/api";

export interface Consent {
  accepts_risk: boolean;
  phrase: string;
  passcode: string;
}

/** What has to be in place, what can go wrong, and the user's own yes. */
export function RealMoney({ data, error, consent, onChange }: { data: AiSpaceMoney | null; error: string; consent: Consent; onChange: (c: Consent) => void }) {
  const missing = data?.checks.filter((c) => !c.passed) ?? [];
  return (
    <div className="space-y-4 rounded-md border border-warn/50 p-4">
      <div className="max-w-[68ch] space-y-2 text-soft">
        <p className="font-semibold text-ink">This is your own money, and you can lose all of it.</p>
        <p>
          Orders go to your Alpaca account. The money stays there, this app cannot withdraw it, and the AI space can only use the amount
          you give it. A sudden fall can take it below its floor before it can sell.
        </p>
        <p>
          It is not proven to make money. In our trial without AI it grew 3.6% a year, while a US stock fund grew 10.3%. The trial with AI
          is not finished.
        </p>
      </div>
      <ErrorNote>{error}</ErrorNote>
      {!data && !error && <Loading label="Checking your account" />}
      {missing.length > 0 && (
        <ul className="border-t border-line">
          {missing.map((c) => (
            <li key={c.id} className="flex items-start gap-3 border-b border-line py-2">
              <span className="mt-0.5">
                <PassMark passed={false} />
              </span>
              <span className="flex-1">{c.label}</span>
              <span className="max-w-[55%] text-right text-body text-muted">{c.detail}</span>
            </li>
          ))}
          <li className="pt-3 text-body text-soft">
            <Link href="/settings?pane=broker" className="underline underline-offset-2 hover:text-ink">
              Open the broker settings
            </Link>
          </li>
        </ul>
      )}
      {data?.ready && (
        <>
          <label className="flex max-w-[68ch] items-start gap-2">
            <input
              type="checkbox"
              className="mt-1 size-4 accent-(--ink)"
              checked={consent.accepts_risk}
              onChange={(e) => onChange({ ...consent, accepts_risk: e.target.checked })}
            />
            <span>I trade at my own risk. I accept that I can lose this money and that nobody will pay it back.</span>
          </label>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={`Type: ${data.phrase}`}>
              <input className={inputClass} value={consent.phrase} required onChange={(e) => onChange({ ...consent, phrase: e.target.value })} />
            </Field>
            <Field label="Passcode">
              <input
                type="password"
                autoComplete="off"
                className={inputClass}
                value={consent.passcode}
                required
                onChange={(e) => onChange({ ...consent, passcode: e.target.value })}
              />
            </Field>
          </div>
        </>
      )}
    </div>
  );
}
