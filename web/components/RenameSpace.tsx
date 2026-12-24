"use client";

import { useEffect, useState } from "react";
import { useToast } from "@/components/ToastProvider";
import { Button, Dialog, ErrorNote, Field, inputClass } from "@/components/ui";
import { put } from "@/lib/api";
import { REFRESH_EVENT } from "@/lib/commands";

interface Named {
  id: string;
  name: string;
  ai: boolean;
}
let open: ((s: Named) => void) | null = null;

/** Asks for a space's new name, from any menu. */
export const askRename = (s: Named) => open?.(s);

const give = async (s: Named, name: string) => {
  await put(`/${s.ai ? "missions" : "spaces"}/${s.id}/name`, { name });
  window.dispatchEvent(new Event(REFRESH_EVENT));
};

function Rename({ s, onClose }: { s: Named; onClose: () => void }) {
  const toast = useToast();
  const [name, setName] = useState(s.name);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const next = name.trim();
  const why = !next ? "Type a name first" : next === s.name ? "That is its name now" : undefined;
  return (
    <Dialog title={`Rename ${s.name}`} onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          if (why) return;
          setBusy(true);
          setError("");
          try {
            await give(s, next);
            const undo = () => void give(s, s.name).catch((x) => toast("bad", `Could not rename ${next}`, x instanceof Error ? x.message : undefined));
            toast("info", `Renamed to ${next}`, undefined, { action: { label: "Undo", run: undo } });
            onClose();
          } catch (x) {
            setError(x instanceof Error ? x.message : "Could not rename it");
            setBusy(false);
          }
        }}
      >
        <Field label="Name">
          <input data-autofocus value={name} maxLength={60} onFocus={(e) => e.target.select()} onChange={(e) => setName(e.target.value)} className={inputClass} />
        </Field>
        <ErrorNote>{error}</ErrorNote>
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" look="primary" busy={busy} disabled={!!why} why={why}>
            Rename
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

/** Mounted once, by the frame. */
export function RenameSpace() {
  const [asked, setAsked] = useState<Named | null>(null);
  useEffect(() => {
    open = setAsked;
    return () => {
      open = null;
    };
  }, []);
  return asked && <Rename key={asked.id} s={asked} onClose={() => setAsked(null)} />;
}
