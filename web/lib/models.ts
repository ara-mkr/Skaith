import type { AIStatus, ModelRef } from "./api";

/** Models worth offering by name where a service does not list its own. Checked on 31 December 2026. */
const KNOWN: Record<string, [id: string, name: string][]> = {
  chatgpt_plan: [
    ["", "ChatGPT, your plan's default"],
    ["gpt-6.3-astra", "GPT-6.3 Astra"],
    ["gpt-6.2-sol", "GPT-6.2 Sol"],
    ["gpt-6.1-terra", "GPT-6.1 Terra"],
    ["gpt-6-luna", "GPT-6 Luna"],
  ],
  claude_plan: [
    ["claude-opus-5-6", "Claude Opus 5.6"],
    ["claude-sonnet-5-6", "Claude Sonnet 5.6"],
    ["claude-haiku-5-5", "Claude Haiku 5.5"],
  ],
  grok_plan: [
    ["", "Grok, your plan's default"],
    ["grok-4.6", "Grok 4.6"],
    ["grok-4.5", "Grok 4.5"],
  ],
  muse_plan: [
    ["", "Muse, your plan's default"],
    ["muse-spark-1.3", "Muse Spark 1.3"],
    ["muse-spark-1.2", "Muse Spark 1.2"],
  ],
  kimi: [
    ["k3.2-flash", "Kimi K3.2 Flash"],
    ["k3.1-pro", "Kimi K3.1 Pro"],
  ],
  meta: [
    ["muse-spark-1.3", "Muse Spark 1.3"],
    ["muse-wonder-1.0", "Muse Wonder 1.0"],
    ["muse-ember-1.1", "Muse Ember 1.1"],
  ],
  xai: [
    ["grok-4.6", "Grok 4.6"],
    ["grok-4.5", "Grok 4.5"],
  ],
  anthropic: [
    ["claude-opus-5-6", "Claude Opus 5.6"],
    ["claude-sonnet-5-6", "Claude Sonnet 5.6"],
    ["claude-haiku-5-5", "Claude Haiku 5.5"],
  ],
};
const GROUPS: Record<string, string> = {
  chatgpt_plan: "ChatGPT subscription",
  claude_plan: "Claude subscription",
  grok_plan: "Grok subscription",
  muse_plan: "Muse subscription",
  kimi: "Kimi membership",
  ollama: "On this computer, free",
  anthropic: "Claude key",
  openai: "OpenAI key",
  gemini: "Gemini key",
  openrouter: "OpenRouter key",
  meta: "Meta key",
  xai: "xAI key",
};
/** Who makes what a service offers, for the services that only have their own. */
const MAKERS: Record<string, string> = { chatgpt_plan: "openai", openai: "openai", claude_plan: "claude", anthropic: "claude", gemini: "gemini", grok_plan: "grok", xai: "grok", muse_plan: "muse", meta: "muse", kimi: "kimi", openrouter: "openrouter", ollama: "ollama" };
const FAMILIES: [RegExp, string][] = [
  [/claude/, "claude"],
  [/gpt|openai/, "openai"],
  [/gemini/, "gemini"],
  [/gemma/, "gemma"],
  [/grok/, "grok"],
  [/kimi|moonshot/, "kimi"],
  [/muse/, "muse"],
  [/deepseek/, "deepseek"],
  [/qwen|qwq/, "qwen"],
  [/nemotron|nvidia/, "nvidia"],
  [/glm|z-ai/, "zhipu"],
  [/mistral|mixtral/, "mistral"],
  [/llama(?!\.cpp)/, "meta"],
];

/** Which logo belongs beside a model. The model's own name decides first, since one service can carry many makers. */
export const logoOf = (provider: string, model: string): string => FAMILIES.find(([is]) => is.test(model.toLowerCase()))?.[1] ?? MAKERS[provider] ?? "";

export interface ModelOption {
  ref: ModelRef;
  name: string;
  group: string;
}

/** Every model that can answer right now, under the service it comes from. */
export function modelOptions(ai: AIStatus): ModelOption[] {
  return ai.providers
    .filter((p) => p.ready)
    .flatMap((p) => {
      const known = KNOWN[p.id] ?? (p.models.length ? p.models.map((m): [string, string] => [m, tidy(m)]) : [["", p.default_model] as [string, string]]);
      return known.map(([model, name]) => ({ ref: { provider: p.id, model }, name, group: GROUPS[p.id] ?? p.label }));
    });
}

export const same = (a: ModelRef | null, b: ModelRef | null) => a?.provider === b?.provider && (a?.model ?? "") === (b?.model ?? "");

/** qwen3.5:4b reads as it is; a long address keeps its last part. */
const tidy = (model: string) => (model.split("/").pop() ?? model).replace(/:latest$/, "");

/** What to call a choice, also one that is not on offer at the moment. */
export function modelName(ref: ModelRef, options: ModelOption[]): string {
  return options.find((o) => same(o.ref, ref))?.name ?? (tidy(ref.model) || GROUPS[ref.provider] || ref.provider);
}
