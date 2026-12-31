"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button, Dialog, ErrorNote, Field, GradeMark, Select, inputClass } from "@/components/ui";
import { post, type AppSettings, type Grade, type SpaceDetail } from "@/lib/api";
import { useApi } from "@/lib/hooks";

/** Fund a new space from a report. */
export function FundDialog({ runId, name, grade, stocks, onClose }: { runId: string; name: string; grade: Grade; stocks: boolean; onClose: () => void }) {
  const router = useRouter();
  const { data: settings } = useApi<AppSettings>("/settings");
  const [title, setTitle] = useState(name);
  const [capital, setCapital] = useState("10000");
  const [drop, setDrop] = useState("20");
  const [daily, setDaily] = useState("6");
  const [auto, setAuto] = useState(true);
  const [venue, setVenue] = useState<"simulated" | "broker_paper">("simulated");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const brokerReady = !!settings?.features.alpaca_broker && stocks;

  async function create() {
    setBusy(true);
    setError("");
    try {
      const made = await post<SpaceDetail>("/spaces", {
        name: title,
        capital: Number(capital),
        run_id: runId,
        venue,
        limits: { max_drawdown: Number(drop) / 100, max_daily_loss: Number(daily) / 100, auto_restart: auto },
      });
      router.push(`/space?id=${made.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not create the space");
      setBusy(false);
    }
  }

  return (
    <Dialog title="Start a space" onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          void create();
        }}
      >
        <p className="text-soft">
          The strategy runs forward from today on real prices. Evidence: <GradeMark grade={grade} />
        </p>
        <Field label="Name">
          <input className={inputClass} value={title} maxLength={60} required onChange={(e) => setTitle(e.target.value)} />
        </Field>
        <Field label="Starting money" hint={venue === "simulated" ? "Simulated dollars." : "Paper dollars in your Alpaca account."}>
          <input className={inputClass} type="number" min={100} max={10000000} value={capital} required onChange={(e) => setCapital(e.target.value)} />
        </Field>
        <div className="grid grid-cols-2 gap-4">
          <Field label="Stop if it falls by" hint="Percent below its highest value">
            <input className={inputClass} type="number" min={1} max={90} value={drop} required onChange={(e) => setDrop(e.target.value)} />
          </Field>
          <Field label="Stop if it loses in a day" hint="Percent of its value">
            <input className={inputClass} type="number" min={1} max={90} value={daily} required onChange={(e) => setDaily(e.target.value)} />
          </Field>
        </div>
        <p className="text-body text-muted">
          Reaching either one sells everything and stops the space. Its losses are then reviewed before it can trade again.
        </p>
        <label className="flex items-center gap-2.5">
          <input type="checkbox" className="size-4 accent-(--ink)" checked={auto} onChange={(e) => setAuto(e.target.checked)} />
          Restart by itself if the review finds a normal loss
        </label>
        {brokerReady && (
          <Field label="Where orders go">
            <Select
              label="Where orders go"
              className="w-full"
              value={venue}
              onChange={setVenue}
              options={[
                { id: "simulated", label: "Built-in simulator" },
                { id: "broker_paper", label: "Your Alpaca paper account" },
              ]}
            />
          </Field>
        )}
        <ErrorNote>{error}</ErrorNote>
        <div className="flex justify-end gap-2">
          <Button look="quiet" onClick={onClose}>
            Cancel
          </Button>
          <Button look="primary" type="submit" busy={busy}>
            Start space
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
