import assert from "node:assert/strict";
import { test } from "node:test";
import type { AIStatus } from "./api.ts";
import { logoOf, modelName, modelOptions, same } from "./models.ts";

const provider = (id: string, ready: boolean, models: string[] = []) => ({ id, label: id, ready, default_model: "its-default", kind: "key" as const, installed: true, help: "", models });
const ai = { providers: [provider("anthropic", false), provider("chatgpt_plan", true), provider("ollama", true, ["qwen3.5:4b", "someone/long-name:latest"]), provider("gemini", true)] } as unknown as AIStatus;

test("only what can answer is offered, with this computer's own models by name", () => {
  const all = modelOptions(ai);
  assert.ok(!all.some((o) => o.ref.provider === "anthropic"));
  assert.deepEqual(all.filter((o) => o.ref.provider === "ollama").map((o) => o.name), ["qwen3.5:4b", "long-name"]);
  assert.deepEqual(all.filter((o) => o.ref.provider === "gemini").map((o) => [o.ref.model, o.name]), [["", "its-default"]]);
});

test("a choice keeps its name when its service is not ready", () => {
  assert.equal(modelName({ provider: "anthropic", model: "claude-opus-5-6" }, modelOptions(ai)), "claude-opus-5-6");
  assert.equal(modelName({ provider: "anthropic", model: "" }, modelOptions(ai)), "Claude key");
  assert.ok(same(null, null) && !same({ provider: "ollama", model: "a" }, null));
});

test("the logo follows the maker of the model, not the service that carries it", () => {
  assert.equal(logoOf("openrouter", "nvidia/nemotron-3.5-super:free"), "nvidia");
  assert.equal(logoOf("ollama", "qwen3.5:4b"), "qwen");
  assert.equal(logoOf("chatgpt_plan", ""), "openai");
  assert.equal(logoOf("fused_free", "ChatGPT gpt-6-luna (your plan) + qwen3.5:4b"), "openai");
  assert.equal(logoOf("nobody", "mystery"), "");
});
