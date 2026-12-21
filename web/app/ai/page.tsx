"use client";

import { useEffect, useState } from "react";
import {
  ArrowRight,
  BookOpen,
  ChevronDown,
  ChevronRight,
  Cpu,
  ExternalLink,
  GitMerge,
  Send,
  ShieldCheck,
} from "lucide-react";
import { useToast } from "@/components/ToastProvider";
import {
  fetchAiModels,
  fetchAiOutputs,
  fetchAiPlaybook,
  fetchAiSpend,
  fetchEnsembleConfig,
  fetchLocalModels,
  fetchSubscriptions,
  runEnsembleChat,
  saveEnsembleConfig,
  type AiModelProvider,
  type AuditEvent,
  type EnsembleConfig,
  type EnsembleResult,
  type EnsembleStrategy,
  type LocalModelsResponse,
  type PlaybookChapter,
  type SpendPayload,
  type SubscriptionCliItem,
} from "@/lib/api";
import { cn, fmtTimestamp } from "@/lib/format";

const SAMPLE_PROMPTS = [
  "Critique a 12-1 momentum strategy on SPY/QQQ after 5 bps costs.",
  "How should I size positions using Fractional Kelly and vol targeting?",
  "When a sleeve hits a 3-loss streak, what post-mortem checks should run?",
];

const DEFAULT_CONFIG: EnsembleConfig = {
  strategy: "blend",
  primary: { provider: "ollama", model: "qwen3.5:2b" },
  secondary: { provider: "ollama", model: "qwen3.5:9b" },
  min_cascade_chars: 80,
};

type AiTab = "router" | "models" | "playbook";

interface ChatMessage {
  role: "user" | "assistant";
  text: string;
  ensemble?: EnsembleResult;
}

export default function AiPage() {
  const toast = useToast();
  const [tab, setTab] = useState<AiTab>("router");
  const [outputs, setOutputs] = useState<AuditEvent[]>([]);
  const [spend, setSpend] = useState<SpendPayload | null>(null);
  const [providers, setProviders] = useState<AiModelProvider[]>([]);
  const [localData, setLocalData] = useState<LocalModelsResponse | null>(null);
  const [subs, setSubs] = useState<SubscriptionCliItem[]>([]);
  const [chapters, setChapters] = useState<PlaybookChapter[]>([]);

  const [config, setConfig] = useState<EnsembleConfig>(DEFAULT_CONFIG);
  const [strategies, setStrategies] = useState<
    Array<{ id: EnsembleStrategy; label: string; summary: string }>
  >([]);
  const [savingRoute, setSavingRoute] = useState(false);

  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [busy, setBusy] = useState(false);
  const [expandedTrace, setExpandedTrace] = useState<number | null>(null);
  const [expandedRow, setExpandedRow] = useState<number | null>(null);

  useEffect(() => {
    fetchAiOutputs()
      .then((res) => setOutputs(res.outputs))
      .catch(() => {});
    fetchAiSpend()
      .then(setSpend)
      .catch(() => {});
    fetchAiModels()
      .then((res) => setProviders(res.providers))
      .catch(() => {});
    fetchLocalModels()
      .then(setLocalData)
      .catch(() => {});
    fetchSubscriptions()
      .then((res) => setSubs(res.items))
      .catch(() => {});
    fetchEnsembleConfig()
      .then((res) => {
        setConfig(res.config);
        setStrategies(res.strategies);
      })
      .catch(() => {});
    fetchAiPlaybook()
      .then((res) => setChapters(res.chapters))
      .catch(() => {});
  }, []);

  async function handleSaveRoute() {
    setSavingRoute(true);
    try {
      const res = await saveEnsembleConfig(config);
      setConfig(res.config);
      toast.push(
        `Saved ${res.config.strategy.toUpperCase()} route (${res.config.primary.provider}:${res.config.primary.model}${
          res.config.strategy !== "single" && res.config.secondary
            ? ` + ${res.config.secondary.provider}:${res.config.secondary.model}`
            : ""
        })`,
        "success"
      );
    } catch (err: unknown) {
      toast.push(err instanceof Error ? err.message : "Failed to save route", "error");
    } finally {
      setSavingRoute(false);
    }
  }

  async function askText(prompt: string) {
    const q = prompt.trim();
    if (!q || busy) return;
    setQuestion("");
    setMessages((prev) => [...prev, { role: "user", text: q }]);
    setBusy(true);
    try {
      const res = await runEnsembleChat(q, config);
      setMessages((prev) => [...prev, { role: "assistant", text: res.final_reply, ensemble: res }]);
    } catch (err: unknown) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: err instanceof Error ? err.message : "Request failed",
        },
      ]);
    } finally {
      setBusy(false);
    }
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    void askText(question);
  }

  const totalSpend = spend?.total_usd ?? 0;
  const dailyCap = spend?.daily_budget_usd ?? 5;
  const spendPct = dailyCap > 0 ? Math.min(100, (totalSpend / dailyCap) * 100) : 0;
  const localModels = localData?.models ?? [];
  const providerList = providers.length
    ? providers
    : [
        { id: "ollama", label: "Ollama (Local / Free)", configured: true, default_model: "qwen3.5:4b", requires_key: false },
        { id: "anthropic", label: "Anthropic (Claude API)", configured: false, default_model: "claude-sonnet-5-5", requires_key: true },
        { id: "openai", label: "OpenAI (GPT API)", configured: false, default_model: "gpt-6.2-sol", requires_key: true },
        { id: "gemini", label: "Google Gemini API", configured: false, default_model: "gemini-4-hydrogen", requires_key: true },
        { id: "openai_compat", label: "OpenAI-Compatible", configured: false, default_model: "local-model", requires_key: false },
      ];

  const activeStratInfo = strategies.find((s) => s.id === config.strategy);

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[16px] font-semibold tracking-tight text-[#F0F3FA]">
            AI Analysts &amp; Multi-Model Router
          </h1>
          <p className="mt-0.5 text-[12px] text-[#787B86]">
            Combine any two models (local Ollama, Claude, GPT, Gemini, or OpenAI-compatible endpoints) using Cascade, Blend, or Vote routing. Analysts never place orders.
          </p>
        </div>

        <div className="flex items-center gap-0.5 rounded border border-[#2A2E39] bg-[#161A25] p-0.5">
          <button
            type="button"
            onClick={() => setTab("router")}
            className={cn(
              "hx-btn inline-flex items-center gap-1.5 rounded px-2.5 py-1 text-[11px] font-medium",
              tab === "router" ? "bg-[#2A2E39] text-[#F0F3FA]" : "text-[#787B86] hover:text-[#D1D4DC]"
            )}
          >
            <GitMerge className="h-3 w-3" aria-hidden="true" />
            <span>Multi-Model Router</span>
          </button>
          <button
            type="button"
            onClick={() => setTab("models")}
            className={cn(
              "hx-btn inline-flex items-center gap-1.5 rounded px-2.5 py-1 text-[11px] font-medium",
              tab === "models" ? "bg-[#2A2E39] text-[#F0F3FA]" : "text-[#787B86] hover:text-[#D1D4DC]"
            )}
          >
            <Cpu className="h-3 w-3" aria-hidden="true" />
            <span>Local &amp; Subscriptions ({localModels.length})</span>
          </button>
          <button
            type="button"
            onClick={() => setTab("playbook")}
            className={cn(
              "hx-btn inline-flex items-center gap-1.5 rounded px-2.5 py-1 text-[11px] font-medium",
              tab === "playbook" ? "bg-[#2A2E39] text-[#F0F3FA]" : "text-[#787B86] hover:text-[#D1D4DC]"
            )}
          >
            <BookOpen className="h-3 w-3" aria-hidden="true" />
            <span>Playbook ({chapters.length})</span>
          </button>
        </div>
      </div>

      {tab === "router" && (
        <>
          {/* Datalist for installed local + preset models */}
          <datalist id="helix-model-suggestions">
            {localModels.map((m) => (
              <option key={`${m.provider}:${m.name}`} value={m.name} />
            ))}
            {providerList.map((p) => (
              <option key={`def-${p.id}`} value={p.default_model} />
            ))}
          </datalist>

          {/* Dual-Model Route Builder */}
          <section className="rounded border border-[#2A2E39] bg-[#161A25] p-3">
            <div className="flex flex-wrap items-end gap-3">
              <label className="block text-[10px] font-semibold uppercase tracking-wider text-[#787B86]">
                Routing Strategy
                <select
                  aria-label="Routing strategy"
                  value={config.strategy}
                  onChange={(e) =>
                    setConfig((prev) => ({
                      ...prev,
                      strategy: e.target.value as EnsembleStrategy,
                    }))
                  }
                  className="mt-1 h-8 rounded border border-[#363A45] bg-[#131722] px-2.5 font-mono text-[11px] text-[#F0F3FA]"
                >
                  <option value="blend">Blend (Draft + Red-Team Critic)</option>
                  <option value="cascade">Cascade (Fast → Deep Efficiency)</option>
                  <option value="vote">Vote (Parallel Consensus)</option>
                  <option value="single">Single Model</option>
                </select>
              </label>

              {/* Primary Model Slot */}
              <div className="flex items-end gap-1.5">
                <label className="block text-[10px] font-semibold uppercase tracking-wider text-[#787B86]">
                  Primary Provider
                  <select
                    aria-label="Primary provider"
                    value={config.primary.provider}
                    onChange={(e) => {
                      const nextP = e.target.value;
                      const def =
                        nextP === "ollama" && localModels[0]
                          ? localModels[0].name
                          : providerList.find((x) => x.id === nextP)?.default_model ?? "llama3.2";
                      setConfig((prev) => ({
                        ...prev,
                        primary: { provider: nextP, model: def },
                      }));
                    }}
                    className="mt-1 h-8 rounded border border-[#363A45] bg-[#131722] px-2 font-mono text-[11px] text-[#F0F3FA]"
                  >
                    {providerList.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.id}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="block text-[10px] font-semibold uppercase tracking-wider text-[#787B86]">
                  Model ID
                  <input
                    list="helix-model-suggestions"
                    aria-label="Primary model ID"
                    value={config.primary.model}
                    onChange={(e) =>
                      setConfig((prev) => ({
                        ...prev,
                        primary: { ...prev.primary, model: e.target.value },
                      }))
                    }
                    placeholder="e.g. qwen3.5:2b"
                    className="hx-input mt-1 h-8 w-44 rounded border border-[#363A45] bg-[#131722] px-2.5 font-mono text-[11px] text-[#F0F3FA]"
                  />
                </label>
              </div>

              {config.strategy !== "single" && (
                <>
                  <ArrowRight className="mb-2 h-4 w-4 shrink-0 text-[#787B86]" aria-hidden="true" />
                  <div className="flex items-end gap-1.5">
                    <label className="block text-[10px] font-semibold uppercase tracking-wider text-[#787B86]">
                      Secondary Provider
                      <select
                        aria-label="Secondary provider"
                        value={config.secondary?.provider ?? "ollama"}
                        onChange={(e) => {
                          const nextP = e.target.value;
                          const def =
                            nextP === "ollama" && localModels.length > 1
                              ? localModels[localModels.length - 1].name
                              : providerList.find((x) => x.id === nextP)?.default_model ??
                                "claude-sonnet-5-5";
                          setConfig((prev) => ({
                            ...prev,
                            secondary: { provider: nextP, model: def },
                          }));
                        }}
                        className="mt-1 h-8 rounded border border-[#363A45] bg-[#131722] px-2 font-mono text-[11px] text-[#F0F3FA]"
                      >
                        {providerList.map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.id}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="block text-[10px] font-semibold uppercase tracking-wider text-[#787B86]">
                      Model ID
                      <input
                        list="helix-model-suggestions"
                        aria-label="Secondary model ID"
                        value={config.secondary?.model ?? ""}
                        onChange={(e) =>
                          setConfig((prev) => ({
                            ...prev,
                            secondary: {
                              provider: prev.secondary?.provider ?? "ollama",
                              model: e.target.value,
                            },
                          }))
                        }
                        placeholder="e.g. qwen3.5:9b"
                        className="hx-input mt-1 h-8 w-44 rounded border border-[#363A45] bg-[#131722] px-2.5 font-mono text-[11px] text-[#F0F3FA]"
                      />
                    </label>
                  </div>
                </>
              )}

              <button
                type="button"
                disabled={savingRoute}
                onClick={() => void handleSaveRoute()}
                className="hx-btn ml-auto h-8 rounded border border-[#363A45] bg-[#1E222D] px-3 text-[11px] font-medium text-[#F0F3FA] hover:bg-[#2A2E39] disabled:opacity-50"
              >
                {savingRoute ? "Saving…" : "Save Route"}
              </button>
            </div>
            {activeStratInfo && (
              <p className="mt-2 text-[11px] text-[#787B86]">
                {activeStratInfo.summary} You can enter any custom model tag supported by your provider or local Ollama/LM Studio server.
              </p>
            )}
          </section>

          <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
            {/* Combined Chat Workbench */}
            <section className="flex h-[440px] flex-col overflow-hidden rounded border border-[#2A2E39] bg-[#161A25]">
              <div className="flex items-center justify-between border-b border-[#2A2E39] px-4 py-2.5">
                <h2 className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[#B2B5BE]">
                  {config.strategy} · {config.primary.provider}:{config.primary.model}
                  {config.strategy !== "single" && config.secondary
                    ? ` → ${config.secondary.provider}:${config.secondary.model}`
                    : ""}
                </h2>
                <span className="font-mono text-[10px] text-[#787B86]">
                  Grounded in Quant Playbook
                </span>
              </div>

              <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-4 text-[12px]">
                {messages.length === 0 ? (
                  <div className="space-y-3">
                    <p className="max-w-xl text-[#787B86]">
                      Run a prompt through your combined model route. In <strong className="text-[#D1D4DC]">Blend</strong> mode, Primary drafts and Secondary performs a red-team audit. In <strong className="text-[#D1D4DC]">Cascade</strong>, fast/free Primary answers first and escalates only when needed.
                    </p>
                    <div className="grid gap-2 sm:grid-cols-3">
                      {SAMPLE_PROMPTS.map((p) => (
                        <button
                          key={p}
                          type="button"
                          onClick={() => void askText(p)}
                          className="hx-btn rounded border border-[#2A2E39] bg-[#131722] p-2.5 text-left text-[11px] leading-relaxed text-[#B2B5BE] hover:border-[#363A45] hover:bg-[#1E222D] hover:text-[#F0F3FA]"
                        >
                          {p}
                        </button>
                      ))}
                    </div>
                  </div>
                ) : (
                  messages.map((m, i) => {
                    const ens = m.ensemble;
                    const traceOpen = expandedTrace === i;
                    return (
                      <div
                        key={i}
                        className={cn(
                          "rounded px-3.5 py-2.5 whitespace-pre-wrap leading-relaxed",
                          m.role === "user"
                            ? "ml-auto max-w-2xl bg-[#1E222D] text-[#F0F3FA]"
                            : "max-w-3xl border border-[#2A2E39] bg-[#131722] text-[#D1D4DC]"
                        )}
                      >
                        <div className="mb-1 flex flex-wrap items-center gap-2 font-mono text-[10px] uppercase text-[#787B86]">
                          <span>{m.role === "user" ? "Operator" : "Council"}</span>
                          {ens && (
                            <>
                              <span
                                className={cn(
                                  "rounded border px-1.5 py-px text-[9px]",
                                  ens.mode === "live_llm"
                                    ? "border-[#089981]/50 text-[#089981]"
                                    : ens.mode === "partial_live"
                                      ? "border-[#D97706]/50 text-[#FBBF24]"
                                      : "border-[#2A2E39] text-[#787B86]"
                                )}
                              >
                                {ens.mode.replace("_", " ")}
                              </span>
                              <span>{ens.total_latency_ms.toFixed(0)}ms</span>
                              <span>{ens.total_input_tokens + ens.total_output_tokens} tok</span>
                              {ens.escalated && (
                                <span className="text-[#FBBF24]">ESCALATED</span>
                              )}
                              {ens.agreement_score !== null && (
                                <span className="text-[#089981]">
                                  AGREE {(ens.agreement_score * 100).toFixed(0)}%
                                </span>
                              )}
                            </>
                          )}
                        </div>
                        {m.text}
                        {ens && ens.steps.length > 0 && (
                          <div className="mt-2 border-t border-[#2A2E39] pt-2">
                            <button
                              type="button"
                              onClick={() => setExpandedTrace(traceOpen ? null : i)}
                              className="inline-flex items-center gap-1 font-mono text-[10px] text-[#787B86] hover:text-[#F0F3FA]"
                            >
                              {traceOpen ? (
                                <ChevronDown className="h-3 w-3" aria-hidden="true" />
                              ) : (
                                <ChevronRight className="h-3 w-3" aria-hidden="true" />
                              )}
                              <span>Execution trace ({ens.steps.length} step(s))</span>
                            </button>
                            {traceOpen && (
                              <div className="mt-2 space-y-2">
                                {ens.steps.map((s, si) => (
                                  <div
                                    key={si}
                                    className="rounded border border-[#2A2E39] bg-[#161A25] p-2 font-mono text-[10px]"
                                  >
                                    <div className="flex flex-wrap justify-between gap-2 text-[#B2B5BE]">
                                      <span>
                                        {s.slot} · {s.provider}:{s.model} ({s.role})
                                      </span>
                                      <span className={s.ok ? "text-[#089981]" : "text-[#F23645]"}>
                                        {s.ok ? `${s.latency_ms}ms · ${s.output_tokens} tok` : s.error}
                                      </span>
                                    </div>
                                    {s.text && (
                                      <p className="mt-1 whitespace-pre-wrap font-sans text-[11px] text-[#787B86]">
                                        {s.text.slice(0, 600)}
                                        {s.text.length > 600 ? "…" : ""}
                                      </p>
                                    )}
                                  </div>
                                ))}
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })
                )}
              </div>

              <form
                onSubmit={handleSubmit}
                className="flex items-center gap-2 border-t border-[#2A2E39] bg-[#131722] p-2.5"
              >
                <input
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Send a prompt through the combined model router…"
                  aria-label="Multi-model router prompt"
                  className="hx-input h-8 min-w-0 flex-1 rounded border border-[#2A2E39] bg-[#161A25] px-3 text-[12px] text-[#F0F3FA] placeholder-[#787B86] focus:border-[#2962FF]"
                />
                <button
                  type="submit"
                  disabled={busy}
                  className="hx-btn inline-flex h-8 items-center gap-1.5 rounded bg-[#2962FF] px-3 text-[12px] font-medium text-white hover:bg-[#1E53E5] disabled:opacity-50"
                >
                  <Send className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{busy ? "Routing…" : "Run"}</span>
                </button>
              </form>
            </section>

            {/* Right Rail: Budget + Guardrails */}
            <div className="flex flex-col gap-4">
              <section className="rounded border border-[#2A2E39] bg-[#161A25] p-4">
                <h2 className="text-[11px] font-semibold uppercase tracking-wider text-[#B2B5BE]">
                  Daily LLM Spend
                </h2>
                <div className="mt-2 flex items-baseline justify-between font-mono tabular-nums">
                  <span className="text-[20px] font-semibold text-[#F0F3FA]">
                    ${totalSpend.toFixed(4)}
                  </span>
                  <span className="text-[11px] text-[#787B86]">/ ${dailyCap.toFixed(2)} cap</span>
                </div>
                <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-[#2A2E39]">
                  <div
                    className={cn(
                      "h-full rounded-full",
                      spendPct >= 90 ? "bg-[#F23645]" : spendPct >= 70 ? "bg-[#D97706]" : "bg-[#2962FF]"
                    )}
                    style={{ width: `${spendPct}%` }}
                  />
                </div>
                <div className="mt-4 space-y-2 border-t border-[#2A2E39] pt-3 font-mono text-[11px]">
                  {spend && Object.keys(spend.spend_by_provider).length > 0 ? (
                    Object.entries(spend.spend_by_provider).map(([prov, usd]) => (
                      <div key={prov} className="flex justify-between">
                        <span className="text-[#B2B5BE]">{prov}</span>
                        <span className="tabular-nums text-[#F0F3FA]">${usd.toFixed(4)}</span>
                      </div>
                    ))
                  ) : (
                    <div className="font-sans text-[11px] text-[#787B86]">
                      Local Ollama runs at $0.00/token.
                    </div>
                  )}
                </div>
              </section>

              <section className="flex-1 rounded border border-[#2A2E39] bg-[#161A25] p-4">
                <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#B2B5BE]">
                  <ShieldCheck className="h-3.5 w-3.5 text-[#089981]" aria-hidden="true" />
                  <span>Routing Guardrails</span>
                </div>
                <ul className="mt-2.5 space-y-2 text-[11px] leading-relaxed text-[#787B86]">
                  <li>
                    <span className="text-[#D1D4DC]">No fake cookies:</span> Helix never scrapes
                    web chat subscriptions or browser sessions.
                  </li>
                  <li>
                    <span className="text-[#D1D4DC]">Cost &amp; latency trace:</span> every council
                    step logs provider, model, tokens, and latency.
                  </li>
                  <li>
                    <span className="text-[#D1D4DC]">Analysts only:</span> LLMs cannot place orders
                    or disable risk limits.
                  </li>
                </ul>
              </section>
            </div>
          </div>
        </>
      )}

      {tab === "models" && (
        <div className="space-y-4">
          {/* Installed Local Models */}
          <section className="overflow-hidden rounded border border-[#2A2E39] bg-[#161A25]">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#2A2E39] px-4 py-2.5">
              <div>
                <h2 className="text-[11px] font-semibold uppercase tracking-wider text-[#B2B5BE]">
                  Detected Local Models ({localModels.length})
                </h2>
                <p className="text-[11px] text-[#787B86]">
                  Live probe of Ollama (`localhost:11434`) and optional `LOCAL_LLM_BASE_URL` (LM Studio / vLLM / llama.cpp).
                </p>
              </div>
              <button
                type="button"
                onClick={() => {
                  fetchLocalModels()
                    .then((res) => {
                      setLocalData(res);
                      toast.push(`Detected ${res.models.length} local model(s)`, "info");
                    })
                    .catch(() => {});
                }}
                className="hx-btn h-7 rounded border border-[#363A45] bg-[#131722] px-2.5 text-[11px] text-[#D1D4DC] hover:bg-[#1E222D]"
              >
                Rescan
              </button>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left font-mono text-[11px]">
                <thead className="border-b border-[#2A2E39] bg-[#131722] text-[10px] uppercase tracking-wider text-[#787B86]">
                  <tr>
                    <th className="px-4 py-2 font-medium">Model</th>
                    <th className="px-4 py-2 font-medium">Provider</th>
                    <th className="px-4 py-2 font-medium">Params</th>
                    <th className="px-4 py-2 font-medium">Quant</th>
                    <th className="px-4 py-2 text-right font-medium">Size</th>
                    <th className="px-4 py-2 text-right font-medium">Assign</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#2A2E39]/60">
                  {localModels.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="px-4 py-6 text-center font-sans text-[#787B86]">
                        No running local models found. Install Ollama and run{" "}
                        <code className="font-mono text-[#D1D4DC]">ollama pull qwen3.5:9b</code>.
                      </td>
                    </tr>
                  ) : (
                    localModels.map((m) => (
                      <tr key={`${m.provider}:${m.name}`} className="hx-row hover:bg-[#1E222D]">
                        <td className="px-4 py-2 font-semibold text-[#F0F3FA]">{m.name}</td>
                        <td className="px-4 py-2 text-[#B2B5BE]">{m.provider}</td>
                        <td className="px-4 py-2 text-[#D1D4DC]">{m.parameter_size || "—"}</td>
                        <td className="px-4 py-2 text-[#787B86]">{m.quantization || "—"}</td>
                        <td className="px-4 py-2 text-right tabular-nums text-[#D1D4DC]">
                          {m.size_gb ? `${m.size_gb.toFixed(1)} GB` : "—"}
                        </td>
                        <td className="px-4 py-2 text-right">
                          <div className="inline-flex gap-1.5">
                            <button
                              type="button"
                              onClick={() => {
                                setConfig((prev) => ({
                                  ...prev,
                                  primary: { provider: m.provider, model: m.name },
                                }));
                                setTab("router");
                                toast.push(`Primary → ${m.name}`, "info");
                              }}
                              className="hx-btn rounded border border-[#363A45] bg-[#131722] px-2 py-0.5 text-[10px] text-[#D1D4DC] hover:border-[#2962FF] hover:text-[#F0F3FA]"
                            >
                              Primary
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setConfig((prev) => ({
                                  ...prev,
                                  secondary: { provider: m.provider, model: m.name },
                                }));
                                setTab("router");
                                toast.push(`Secondary → ${m.name}`, "info");
                              }}
                              className="hx-btn rounded border border-[#363A45] bg-[#131722] px-2 py-0.5 text-[10px] text-[#D1D4DC] hover:border-[#2962FF] hover:text-[#F0F3FA]"
                            >
                              Secondary
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>

          {/* Subscriptions & Official CLI Detection */}
          <section className="rounded border border-[#2A2E39] bg-[#161A25] p-4">
            <h2 className="text-[11px] font-semibold uppercase tracking-wider text-[#B2B5BE]">
              Subscriptions &amp; Official Local CLIs
            </h2>
            <p className="mt-1 text-[11px] leading-relaxed text-[#787B86]">
              Binary presence check only — Helix never reads cookies, tokens, or keychain files. Consumer web subscriptions (Claude Pro/Max, ChatGPT Plus/Pro, Gemini Advanced) do not issue headless API keys; use developer API keys or free local Ollama for 24/7 VPS automation.
            </p>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              {subs.map((item) => (
                <div
                  key={item.id}
                  className="rounded border border-[#2A2E39] bg-[#131722] p-3 text-[12px]"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-[#F0F3FA]">{item.label}</span>
                    <span
                      className={cn(
                        "rounded border px-1.5 py-px font-mono text-[9px] font-semibold",
                        item.installed
                          ? "border-[#089981]/50 bg-[#089981]/10 text-[#089981]"
                          : "border-[#2A2E39] text-[#787B86]"
                      )}
                    >
                      {item.installed ? "INSTALLED" : "NOT FOUND"}
                    </span>
                  </div>
                  <div className="mt-1 font-mono text-[10px] text-[#787B86]">
                    {item.installed ? item.path : `Binary: ${item.binary}`}
                  </div>
                  <p className="mt-1.5 text-[11px] leading-relaxed text-[#B2B5BE]">{item.note}</p>
                  <a
                    href={item.docs_url}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-2 inline-flex items-center gap-1 font-mono text-[10px] text-[#2962FF] hover:underline"
                  >
                    Official docs <ExternalLink className="h-3 w-3" aria-hidden="true" />
                  </a>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      {tab === "playbook" && (
        <div className="grid gap-4 md:grid-cols-2">
          {chapters.map((ch) => (
            <article
              key={ch.id}
              className="flex flex-col rounded border border-[#2A2E39] bg-[#161A25] p-4"
            >
              <div className="flex items-start justify-between gap-2 border-b border-[#2A2E39] pb-2">
                <h2 className="text-[13px] font-semibold text-[#F0F3FA]">{ch.title}</h2>
                <span className="shrink-0 rounded border border-[#363A45] bg-[#131722] px-1.5 py-0.5 font-mono text-[9px] uppercase text-[#B2B5BE]">
                  {ch.category}
                </span>
              </div>
              <ul className="mt-3 list-disc space-y-1.5 pl-4 text-[12px] leading-relaxed text-[#D1D4DC]">
                {ch.principles.map((p) => (
                  <li key={p}>{p}</li>
                ))}
              </ul>
              <div className="mt-3 space-y-1 rounded border border-[#2A2E39] bg-[#131722] px-3 py-2 font-mono text-[10px] text-[#B2B5BE]">
                {ch.formulas.map((f) => (
                  <div key={f}>{f}</div>
                ))}
              </div>
              <div className="mt-3 border-t border-[#2A2E39]/70 pt-2">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-[#F23645]">
                  Red Flags
                </div>
                <ul className="mt-1 space-y-1 text-[11px] text-[#787B86]">
                  {ch.red_flags.map((rf) => (
                    <li key={rf}>· {rf}</li>
                  ))}
                </ul>
              </div>
            </article>
          ))}
        </div>
      )}

      {/* Analyst Output Feed */}
      <section className="overflow-hidden rounded border border-[#2A2E39] bg-[#161A25]">
        <div className="border-b border-[#2A2E39] px-4 py-2.5">
          <h2 className="text-[11px] font-semibold uppercase tracking-wider text-[#B2B5BE]">
            Analyst &amp; Router Audit Feed ({outputs.length})
          </h2>
        </div>
        {outputs.length === 0 ? (
          <div className="p-6 text-center text-[12px] text-[#787B86]">
            No structured analyst or router events logged yet.
          </div>
        ) : (
          <div className="divide-y divide-[#2A2E39]/60">
            {outputs.map((ev, i) => {
              const open = expandedRow === i;
              return (
                <div key={`${ev.timestamp}-${i}`}>
                  <button
                    type="button"
                    onClick={() => setExpandedRow(open ? null : i)}
                    className="hx-row flex w-full items-center justify-between gap-4 px-4 py-2.5 text-left hover:bg-[#1E222D]"
                  >
                    <div className="flex min-w-0 items-center gap-2.5">
                      {open ? (
                        <ChevronDown className="h-3.5 w-3.5 shrink-0 text-[#787B86]" aria-hidden="true" />
                      ) : (
                        <ChevronRight className="h-3.5 w-3.5 shrink-0 text-[#787B86]" aria-hidden="true" />
                      )}
                      <span className="font-mono text-[12px] font-medium text-[#F0F3FA]">
                        {ev.action}
                      </span>
                      <span className="truncate font-mono text-[11px] text-[#787B86]">
                        {JSON.stringify(ev.payload)}
                      </span>
                    </div>
                    <span className="shrink-0 font-mono text-[10px] tabular-nums text-[#787B86]">
                      {fmtTimestamp(ev.timestamp)}
                    </span>
                  </button>
                  {open && (
                    <pre className="overflow-x-auto border-t border-[#2A2E39]/60 bg-[#131722] px-10 py-3 font-mono text-[11px] text-[#D1D4DC]">
                      {JSON.stringify(ev.payload, null, 2)}
                    </pre>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
