"use client";

import { useState } from "react";
import { Button, Dialog, ErrorNote, Field, inputClass } from "@/components/ui";
import { type Universe } from "@/lib/api";
import { useApi } from "@/lib/hooks";

export function SearchDialog({ onClose, onStart }: { onClose: () => void; onStart: (goal: object) => Promise<void> }) {
  const { data } = useApi<{ universes: Universe[] }>("/universes");
  const [universe, setUniverse] = useState("cross_asset");
  const [sharpe, setSharpe] = useState("0.7");
  const [drop, setDrop] = useState("25");
  const [attempts, setAttempts] = useState("40");
  const [error, setError] = useState("");
  const picked = data?.universes.find((u) => u.id === universe);
  return (
    <Dialog title="Search for a strategy" onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          onStart({
            universe_id: universe,
            min_sharpe: Number(sharpe),
            max_drawdown: Number(drop) / 100,
            attempts: Number(attempts),
            seed: Math.floor(Math.random() * 1e6),
          }).catch((err: Error) => setError(err.message));
        }}
      >
        <p className="text-soft">
          It tries many ideas on the earlier data, picks one, and checks that one on later data. Every idea counts against the
          final score, so more tries mean a higher bar.
        </p>
        <Field label="Trade" hint={picked?.warning || picked?.symbols.join(", ")}>
          <select className={inputClass} value={universe} onChange={(e) => setUniverse(e.target.value)}>
            {data?.universes.map((u) => (
              <option key={u.id} value={u.id}>
                {u.name}
              </option>
            ))}
          </select>
        </Field>
        <div className="grid grid-cols-3 gap-4">
          <Field label="Sharpe at least">
            <input type="number" step="0.1" min={0} max={3} className={inputClass} value={sharpe} onChange={(e) => setSharpe(e.target.value)} />
          </Field>
          <Field label="Worst fall %">
            <input type="number" min={1} max={90} className={inputClass} value={drop} onChange={(e) => setDrop(e.target.value)} />
          </Field>
          <Field label="Ideas to try">
            <input type="number" min={8} max={200} className={inputClass} value={attempts} onChange={(e) => setAttempts(e.target.value)} />
          </Field>
        </div>
        <ErrorNote>{error}</ErrorNote>
        <div className="flex justify-end gap-2">
          <Button look="quiet" onClick={onClose}>
            Cancel
          </Button>
          <Button look="primary" type="submit">
            Start search
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
