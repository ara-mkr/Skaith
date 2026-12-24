"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button, Dialog, ErrorNote, Field, Loading, PassMark, inputClass } from "@/components/ui";
import { post, type LiveReadiness, type SpaceDetail } from "@/lib/api";
import { dollars as money } from "@/lib/format";
import { useApi } from "@/lib/hooks";

export function GoLive({ space, onClose }: { space: SpaceDetail; onClose: () => void }) {
  const router = useRouter();
  const { data, error } = useApi<LiveReadiness>(`/spaces/${space.id}/live`);
  const [capital, setCapital] = useState("");
  const [phrase, setPhrase] = useState("");
  const [passcode, setPasscode] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState("");
  async function open() {
    setBusy(true);
    setFailed("");
    try {
      const made = await post<SpaceDetail>(`/spaces/${space.id}/live`, { capital: Number(capital), phrase, passcode });
      onClose();
      router.push(`/space?id=${made.id}`);
    } catch (e) {
      setFailed(e instanceof Error ? e.message : "Could not open the space");
      setBusy(false);
    }
  }
  return (
    <Dialog title="Trade with real money" onClose={onClose}>
      <p className="text-soft">
        Orders go to your own Alpaca account. Your money stays at the broker, and this app cannot withdraw it. Every line below
        must pass first.
      </p>
      <ErrorNote>{error}</ErrorNote>
      {!data && !error && <Loading label="Checking" />}
      <ul className="mt-4 border-t border-line">
        {data?.checks.map((c) => (
          <li key={c.id} className="flex items-start gap-3 border-b border-line py-2">
            <span className="mt-0.5">
              <PassMark passed={c.passed} />
            </span>
            <span className="flex-1">{c.label}</span>
            <span className="max-w-[45%] text-right text-body text-muted">{c.detail}</span>
          </li>
        ))}
      </ul>
      {data?.ready && (
        <form
          className="mt-5 space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            void open();
          }}
        >
          <p className="text-soft">You can lose this money. Past results, including these, do not guarantee anything.</p>
          <Field label="Starting money" hint={`At most ${money(data.max_capital)}, a tenth of your account, until it has 30 good days.`}>
            <input type="number" className={inputClass} min={1} max={data.max_capital} value={capital} required onChange={(e) => setCapital(e.target.value)} />
          </Field>
          <Field label={`Type: ${data.phrase}`}>
            <input className={inputClass} value={phrase} required onChange={(e) => setPhrase(e.target.value)} />
          </Field>
          <Field label="Passcode">
            <input type="password" autoComplete="off" className={inputClass} value={passcode} required onChange={(e) => setPasscode(e.target.value)} />
          </Field>
          <ErrorNote>{failed}</ErrorNote>
          <Button look="destroy" type="submit" busy={busy} disabled={phrase !== data.phrase}>
            Start trading real money
          </Button>
        </form>
      )}
    </Dialog>
  );
}
