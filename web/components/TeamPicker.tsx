"use client";

import { useId } from "react";
import { Field, Select, inputClass } from "@/components/ui";
import type { AIStatus, ModelRef } from "@/lib/api";
import { useApi } from "@/lib/hooks";

type Provider = AIStatus["providers"][number];

export function whyNotReady(p: Provider): string {
  if (p.ready) return "";
  if (p.kind === "key") return "needs a key";
  if (p.kind === "local") return "not running";
  return p.installed ? "signed out" : "not installed";
}

function ModelName({ provider, value, onChange }: { provider: Provider; value: string; onChange: (v: string) => void }) {
  const list = useId();
  const offered = useApi<{ models: { id: string; name: string }[] }>(provider.id === "openrouter" ? "/ai/openrouter-models" : null);
  if (provider.models.length)
    return (
      <Field label="Model">
        <Select
          label="Model"
          className="w-full"
          value={value || provider.models[0]}
          onChange={onChange}
          options={provider.models.map((m) => ({ id: m, label: m }))}
        />
      </Field>
    );
  return (
    <Field label="Model" hint={`Leave empty for ${provider.default_model}`}>
      <input
        key={provider.id}
        className={inputClass}
        defaultValue={value}
        placeholder={provider.default_model}
        list={offered.data?.models.length ? list : undefined}
        spellCheck={false}
        onBlur={(e) => e.target.value.trim() !== value && onChange(e.target.value.trim())}
      />
      {!!offered.data?.models.length && (
        <datalist id={list}>
          {offered.data.models.map((m) => (
            <option key={m.id} value={m.id}>
              {m.name}
            </option>
          ))}
        </datalist>
      )}
    </Field>
  );
}

/** One model: where it runs, and which one. `empty` is the choice that means "none of these". */
export function ModelPicker({
  label,
  ai,
  value,
  empty,
  extra = [],
  onChange,
}: {
  label: string;
  ai: AIStatus;
  value: ModelRef | null;
  empty: string;
  extra?: { id: string; label: string }[];
  onChange: (v: ModelRef | null) => void;
}) {
  const chosen = ai.providers.find((p) => p.id === value?.provider);
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <Field label={label}>
        <Select
          label={label}
          className="w-full"
          value={value?.provider ?? ""}
          onChange={(provider) => onChange(provider ? { provider, model: "" } : null)}
          options={[
            { id: "", label: empty },
            ...ai.providers.map((p) => ({ id: p.id as string, label: p.ready ? p.label : `${p.label} (${whyNotReady(p)})`, disabled: !p.ready })),
            ...extra,
          ]}
        />
      </Field>
      {chosen && value && <ModelName provider={chosen} value={value.model} onChange={(model) => onChange({ provider: chosen.id, model })} />}
    </div>
  );
}
