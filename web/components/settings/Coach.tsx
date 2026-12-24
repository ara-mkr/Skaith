"use client";

import { useEffect, useState } from "react";
import { useToast } from "@/components/ToastProvider";
import { Button, Field, Section, inputClass } from "@/components/ui";
import { del, type AppSettings, type VoiceState } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import type { Save } from "./save";

export function Coach({ data, save }: { data: AppSettings; save: Save }) {
  const { assistant } = data.ai;
  const [name, setName] = useState(assistant.chosen);
  const voice = useApi<VoiceState>("/voice");
  const toast = useToast();
  useEffect(() => setName(assistant.chosen), [assistant.chosen]);
  return (
    <Section title="Trading coach" note={`On the Trade page you call it with "Hey ${assistant.name}". Left empty, the name follows the model you use.`}>
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          void save("/settings/assistant", { name }, name.trim() ? "Name saved" : "The name follows the model again");
        }}
      >
        <div className="w-60">
          <Field label="Name">
            <input className={inputClass} maxLength={24} placeholder={assistant.name} value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
        </div>
        <Button type="submit" disabled={name.trim() === assistant.chosen} why="Nothing has changed">
          Save
        </Button>
        {assistant.chosen && (
          <Button look="quiet" onClick={() => void save("/settings/assistant", { name: "" }, "The name follows the model again")}>
            Use the model&apos;s name
          </Button>
        )}
      </form>
      {voice.data?.possible && voice.data.status === "ready" && (
        <p className="mt-4 text-soft">
          The voice files take up {Math.round(voice.data.total / 1e6)} MB.{" "}
          <button
            type="button"
            className="underline underline-offset-2 hover:text-ink"
            onClick={async () => {
              try {
                await del("/voice/files");
                await voice.reload();
                toast("good", "Voice files removed");
              } catch (e) {
                toast("bad", "Not removed", e instanceof Error ? e.message : "");
              }
            }}
          >
            Remove them
          </button>
        </p>
      )}
    </Section>
  );
}
