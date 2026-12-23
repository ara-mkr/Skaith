"use client";

import { ModelPicker, whyNotReady } from "@/components/TeamPicker";
import { Section } from "@/components/ui";
import type { AppSettings } from "@/lib/api";
import { KeyConnection, Row } from "./ConnectionRow";
import type { Save } from "./save";

const KEYS = [
  { id: "openrouter", name: "OpenRouter", key: "OPENROUTER_API_KEY", note: "One key for models from every large vendor" },
  { id: "anthropic", name: "Claude", key: "ANTHROPIC_API_KEY" },
  { id: "openai", name: "OpenAI", key: "OPENAI_API_KEY" },
  { id: "gemini", name: "Gemini", key: "GEMINI_API_KEY" },
];

export function Models({ data, save }: { data: AppSettings; save: Save }) {
  const { ai } = data;
  const current = ai.preference;
  const free = ai.providers.filter((p) => p.kind !== "key");
  return (
    <>
      <Section title="In use" note={`Answering now: ${ai.active.provider === "builtin" ? "the built-in assistant" : ai.active.model}`}>
        <div className="space-y-4">
          <ModelPicker
            label="Lead model"
            ai={ai}
            value={current.provider === "auto" ? null : { provider: current.provider, model: current.model }}
            empty="Best one connected"
            extra={[{ id: "builtin", label: "Built-in assistant only" }]}
            onChange={(v) => void save("/settings/ai", { provider: v?.provider ?? "auto", model: v?.model ?? "", partner: current.partner }, "Model changed")}
          />
          <ModelPicker
            label="Second model"
            ai={ai}
            value={current.partner}
            empty="None"
            onChange={(partner) => void save("/settings/ai", { provider: current.provider, model: current.model, partner }, partner ? "Models connected" : "Using one model")}
          />
          <p className="text-muted">With two, both answer on their own and the lead merges the answers. That takes about twice as long and uses both.</p>
        </div>
      </Section>

      <Section title="Keys" note={`Hosted models stop at $${ai.daily_budget_usd.toFixed(2)} a day.`}>
        <ul className="border-t border-line">
          {KEYS.map((k) => (
            <KeyConnection
              key={k.id}
              name={k.name}
              note={k.note}
              keys={[{ name: k.key, label: "API key" }]}
              saved={!!data.encrypted_keys[k.key]}
              outside={ai.providers.some((p) => p.id === k.id && p.ready) && !data.encrypted_keys[k.key]}
              ending={data.key_endings[k.key]}
              test={k.id}
              save={save}
            />
          ))}
        </ul>
      </Section>

      <Section title="Subscriptions and local models" note="A subscription is used through the company's own app on this computer and counts towards your plan's limits. A model on this computer is free.">
        <ul className="border-t border-line">
          {free.map((p) => (
            <Row
              key={p.id}
              name={p.label}
              on={p.ready}
              state={p.ready ? "Connected" : whyNotReady(p).replace(/^./, (c) => c.toUpperCase())}
              note={p.ready ? undefined : p.kind === "local" ? "Start Ollama to use it" : p.installed ? p.help : `Install ${p.id === "claude_plan" ? "Claude Code" : "Codex"} to use it`}
            />
          ))}
        </ul>
      </Section>
    </>
  );
}
