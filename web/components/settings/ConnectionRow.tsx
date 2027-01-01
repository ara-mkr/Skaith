"use client";

import { useId, useState, type ReactNode } from "react";
import { ModelLogo } from "@/components/ModelLogo";
import { Button, Dialog, Field, Menu, inputClass } from "@/components/ui";
import { post } from "@/lib/api";
import { cn } from "@/lib/format";
import type { Save } from "./save";

interface Result {
  ok: boolean;
  message: string;
}

/** Something the app connects to: its name, whether it is connected, and one thing to do about it. `doubt` is set when its last test failed. */
export function Row({ name, logo, note, state, on, doubt, actions, children }: { name: string; logo?: string; note?: ReactNode; state: string; on: boolean; doubt?: boolean; actions?: ReactNode; children?: ReactNode }) {
  return (
    <li className="border-b border-line py-2">
      <div className="flex min-h-8 items-center gap-4">
        <div className="min-w-0 flex-1">
          <p className="flex items-center gap-2 font-medium">
            {logo && <ModelLogo of={logo} className="size-4" />}
            {name}
          </p>
          {note && <p className="text-muted">{note}</p>}
        </div>
        <span className={cn("shrink-0", on ? cn("dot text-soft", doubt ? "[--dot:var(--warn)]" : "[--dot:var(--brand)]") : "text-muted")}>{state}</span>
        {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
      </div>
      {children}
    </li>
  );
}

/** A connection made with one or more keys. The field is only there while a key is being typed. */
export function KeyConnection({
  name,
  logo,
  note,
  keys,
  saved,
  outside,
  ending,
  test,
  save,
  passcode,
}: {
  name: string;
  logo?: string;
  note?: ReactNode;
  keys: { name: string; label: string }[];
  saved: boolean;
  /** Working on a key from the settings file, which this screen cannot change. */
  outside?: boolean;
  ending?: string;
  /** The service to ask whether the key works. */
  test?: string;
  save: Save;
  /** Asks for the passcode with the keys. */
  passcode?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [values, setValues] = useState<Record<string, string>>({});
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState<"" | "save" | "test">("");
  const [result, setResult] = useState<Result | null>(null);
  const form = useId();
  const ready = keys.every((k) => values[k.name]?.trim()) && (!passcode || code);

  const check = async () => {
    if (!test) return;
    setBusy("test");
    setResult(null);
    try {
      setResult(await post<Result>(`/settings/connections/${test}/test`));
    } catch (e) {
      setResult({ ok: false, message: e instanceof Error ? e.message : "Could not test it" });
    }
    setBusy("");
  };
  const write = async (next: (key: string) => string, done: string) => {
    setBusy("save");
    setResult(null);
    let ok = true;
    for (const [i, k] of keys.entries()) {
      ok = ok && (await save("/settings/keys", { key: k.name, value: next(k.name), passcode: code }, i === keys.length - 1 ? done : ""));
    }
    setBusy("");
    return ok;
  };
  const close = () => {
    setOpen(false);
    setValues({});
    setCode("");
  };

  return (
    <Row
      name={name}
      logo={logo}
      note={note}
      on={saved || !!outside}
      doubt={result?.ok === false}
      state={saved ? (ending ? `Ends in ${ending}` : "Connected") : outside ? "Set in the settings file" : "Not connected"}
      actions={
        <>
          <Button small aria-expanded={open} aria-controls={form} disabled={!!busy} why="Still working on the last change" onClick={() => (open ? close() : setOpen(true))}>
            {open ? "Cancel" : saved ? "Replace…" : "Connect…"}
          </Button>
          {(saved || outside) && (
            <Menu
              label={`More for ${name}`}
              items={[
                ...(test ? [{ label: "Test connection", onSelect: () => void check() }] : []),
                ...(saved ? [{ label: "Remove key…", destructive: true, onSelect: () => setRemoving(true) }] : []),
              ]}
            />
          )}
        </>
      }
    >
      {open && (
        <form
          id={form}
          className="space-y-3 pt-2 pb-3"
          onSubmit={(e) => {
            e.preventDefault();
            void write((k) => values[k].trim(), `${name} key saved`).then((ok) => {
              if (!ok) return;
              close();
              void check();
            });
          }}
        >
          {keys.map((k, i) => (
            <Field key={k.name} label={k.label}>
              <input
                type="password"
                autoComplete="off"
                autoFocus={!i}
                spellCheck={false}
                className={inputClass}
                value={values[k.name] ?? ""}
                onChange={(e) => setValues({ ...values, [k.name]: e.target.value })}
                onKeyDown={(e) => e.key === "Escape" && close()}
              />
            </Field>
          ))}
          {passcode && (
            <Field label="Passcode">
              <input type="password" autoComplete="off" className={inputClass} value={code} onChange={(e) => setCode(e.target.value)} />
            </Field>
          )}
          <Button type="submit" busy={busy === "save"} disabled={!ready} why="Fill in every field first">
            Save
          </Button>
        </form>
      )}
      {(busy === "test" || result) && (
        <p role="status" className={cn("dot pb-1", busy === "test" ? "text-muted" : "text-soft", result && (result.ok ? "[--dot:var(--brand)]" : "[--dot:var(--down)]"))}>
          {result ? result.message : "Testing the connection"}
        </p>
      )}
      {removing && (
        <Dialog title={`Remove the ${name} key?`} onClose={() => setRemoving(false)}>
          <p className="text-soft">Anything that uses it stops working until you add a key again. The key itself stays valid at the service that made it.</p>
          {passcode && (
            <div className="mt-4">
              <Field label="Passcode">
                <input type="password" autoComplete="off" className={inputClass} value={code} onChange={(e) => setCode(e.target.value)} />
              </Field>
            </div>
          )}
          <div className="mt-6 flex justify-end gap-2">
            <Button look="quiet" onClick={() => setRemoving(false)}>
              Cancel
            </Button>
            <Button look="destroy" busy={busy === "save"} disabled={passcode && !code} why="Type your passcode first" onClick={() => void write(() => "", `${name} key removed`).then((ok) => ok && (setRemoving(false), setCode("")))}>
              Remove key
            </Button>
          </div>
        </Dialog>
      )}
    </Row>
  );
}
