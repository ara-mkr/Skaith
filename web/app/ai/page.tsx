"use client";

import { useEffect, useState } from "react";
import { ChevronDown, ChevronRight, Send, ShieldCheck } from "lucide-react";
import {
  fetchAiOutputs,
  fetchAiSpend,
  sendAiChat,
  type AuditEvent,
  type SpendPayload,
} from "@/lib/api";
import { cn, fmtTimestamp } from "@/lib/format";

const SAMPLE_PROMPTS = [
  "Propose a volatility-regime filter hypothesis for trend-following ETFs.",
  "Design a falsifiable test for overnight vs intraday SPY momentum.",
  "What checks prevent LLM look-ahead contamination on historical news?",
];

export default function AiPage() {
  const [outputs, setOutputs] = useState<AuditEvent[]>([]);
  const [spend, setSpend] = useState<SpendPayload | null>(null);
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<
    Array<{ role: "user" | "assistant"; text: string; provider?: string }>
  >([]);
  const [busy, setBusy] = useState(false);
  const [expandedRow, setExpandedRow] = useState<number | null>(null);

  useEffect(() => {
    fetchAiOutputs()
      .then((res) => setOutputs(res.outputs))
      .catch(() => {});
    fetchAiSpend()
      .then(setSpend)
      .catch(() => {});
  }, []);

  async function askText(prompt: string) {
    const q = prompt.trim();
    if (!q || busy) return;
    setQuestion("");
    setMessages((prev) => [...prev, { role: "user", text: q }]);
    setBusy(true);
    try {
      const res = await sendAiChat(q);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", text: res.reply, provider: res.provider },
      ]);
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

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4">
      <div>
        <h1 className="text-[16px] font-semibold tracking-tight text-[#F0F3FA]">
          AI Analysts
        </h1>
        <p className="mt-0.5 text-[12px] text-[#787B86]">
          BYO-key analysts (Anthropic, OpenAI, Gemini, Ollama). Outputs are structured features
          and hypotheses only — LLMs never place orders.
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
        {/* Research Assistant Chat Workbench */}
        <section className="flex h-[420px] flex-col overflow-hidden rounded border border-[#2A2E39] bg-[#161A25]">
          <div className="flex items-center justify-between border-b border-[#2A2E39] px-4 py-2.5">
            <h2 className="text-[11px] font-semibold uppercase tracking-wider text-[#B2B5BE]">
              Research Assistant
            </h2>
            <span className="font-mono text-[10px] text-[#787B86]">
              All proposals require Phase 3 WF + DSR/PBO
            </span>
          </div>

          <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-4 text-[12px]">
            {messages.length === 0 ? (
              <div className="space-y-3">
                <p className="max-w-xl text-[#787B86]">
                  Ask for falsifiable trading hypotheses, feature ideas, or diagnostic checks on
                  your backtest runs. Consumer chat subscriptions do not include API access —
                  use developer API keys or local Ollama.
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
              messages.map((m, i) => (
                <div
                  key={i}
                  className={cn(
                    "rounded px-3.5 py-2.5 leading-relaxed",
                    m.role === "user"
                      ? "ml-auto max-w-2xl bg-[#1E222D] text-[#F0F3FA]"
                      : "max-w-2xl border border-[#2A2E39] bg-[#131722] text-[#D1D4DC]"
                  )}
                >
                  <div className="mb-1 flex items-center gap-2 font-mono text-[10px] uppercase text-[#787B86]">
                    <span>{m.role === "user" ? "Operator" : "Research Assistant"}</span>
                    {m.provider && (
                      <span className="rounded bg-[#1E222D] px-1.5 py-px text-[9px] text-[#B2B5BE]">
                        {m.provider}
                      </span>
                    )}
                  </div>
                  {m.text}
                </div>
              ))
            )}
          </div>

          <form
            onSubmit={handleSubmit}
            className="flex items-center gap-2 border-t border-[#2A2E39] bg-[#131722] p-2.5"
          >
            <input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask for a hypothesis to test through walk-forward validation…"
              aria-label="Research assistant prompt"
              className="hx-input h-8 min-w-0 flex-1 rounded border border-[#2A2E39] bg-[#161A25] px-3 text-[12px] text-[#F0F3FA] placeholder-[#787B86] focus:border-[#2962FF]"
            />
            <button
              type="submit"
              disabled={busy}
              className="hx-btn inline-flex h-8 items-center gap-1.5 rounded bg-[#2962FF] px-3 text-[12px] font-medium text-white hover:bg-[#1E53E5] disabled:opacity-50"
            >
              <Send className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{busy ? "Sending…" : "Send"}</span>
            </button>
          </form>
        </section>

        {/* Right Column: Budget + Guardrails */}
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
                  No LLM spend logged today.
                </div>
              )}
            </div>
          </section>

          <section className="flex-1 rounded border border-[#2A2E39] bg-[#161A25] p-4">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#B2B5BE]">
              <ShieldCheck className="h-3.5 w-3.5 text-[#089981]" aria-hidden="true" />
              <span>Guardrails Active</span>
            </div>
            <ul className="mt-2.5 space-y-2 text-[11px] leading-relaxed text-[#787B86]">
              <li>
                <span className="text-[#D1D4DC]">Untrusted text sandbox:</span> news and filings
                are delimited as data with zero tool execution.
              </li>
              <li>
                <span className="text-[#D1D4DC]">Schema clamp:</span> invalid JSON or
                out-of-range scores are dropped to no-signal.
              </li>
              <li>
                <span className="text-[#D1D4DC]">Cutoff labeling:</span> historical LLM-feature
                backtests prior to model cutoff are tagged contaminated.
              </li>
            </ul>
          </section>
        </div>
      </div>

      {/* Analyst Output Feed */}
      <section className="overflow-hidden rounded border border-[#2A2E39] bg-[#161A25]">
        <div className="flex items-center justify-between border-b border-[#2A2E39] px-4 py-2.5">
          <h2 className="text-[11px] font-semibold uppercase tracking-wider text-[#B2B5BE]">
            Analyst Output Feed ({outputs.length})
          </h2>
        </div>

        {outputs.length === 0 ? (
          <div className="p-6 text-center text-[12px] text-[#787B86]">
            No structured analyst outputs logged yet.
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
