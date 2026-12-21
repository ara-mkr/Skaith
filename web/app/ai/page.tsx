"use client";

import { useEffect, useState } from "react";
import {
  fetchAiOutputs,
  fetchAiSpend,
  sendAiChat,
  type AuditEvent,
  type SpendPayload,
} from "@/lib/api";

export default function AiPage() {
  const [outputs, setOutputs] = useState<AuditEvent[]>([]);
  const [spend, setSpend] = useState<SpendPayload | null>(null);
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<Array<{ role: string; text: string }>>([]);

  useEffect(() => {
    fetchAiOutputs()
      .then((res) => setOutputs(res.outputs))
      .catch(() => {});
    fetchAiSpend()
      .then(setSpend)
      .catch(() => {});
  }, []);

  async function handleAsk(e: React.FormEvent) {
    e.preventDefault();
    if (!question.trim()) return;
    const q = question.trim();
    setQuestion("");
    setMessages((prev) => [...prev, { role: "user", text: q }]);
    try {
      const res = await sendAiChat(q);
      setMessages((prev) => [...prev, { role: "assistant", text: res.reply }]);
    } catch (err: unknown) {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", text: err instanceof Error ? err.message : "Request failed" },
      ]);
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div>
        <h1 className="text-lg font-semibold tracking-tight text-zinc-50">AI Analysts</h1>
        <p className="mt-1 text-xs text-zinc-400">
          BYO-key analysts (Claude, GPT, Gemini, Ollama). Outputs are structured features and
          hypotheses only — LLMs never place orders.
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="rounded border border-[#23232a] bg-[#0f0f12] p-4 lg:col-span-2">
          <div className="text-xs font-medium uppercase tracking-wider text-zinc-400">
            Research Assistant
          </div>
          <div className="mt-3 max-h-64 space-y-2 overflow-y-auto text-xs">
            {messages.length === 0 ? (
              <p className="text-zinc-500">
                Ask for falsifiable hypotheses to test through Phase 3 walk-forward &amp; DSR/PBO.
              </p>
            ) : (
              messages.map((m, i) => (
                <div
                  key={i}
                  className={`rounded border px-3 py-2 ${
                    m.role === "user"
                      ? "border-[#2c2c35] bg-zinc-900 text-zinc-100"
                      : "border-emerald-500/20 bg-emerald-500/5 text-zinc-300"
                  }`}
                >
                  {m.text}
                </div>
              ))
            )}
          </div>
          <form onSubmit={handleAsk} className="mt-3 flex gap-2">
            <input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="e.g. Suggest a vol-regime filter hypothesis..."
              className="flex-1 rounded border border-[#23232a] bg-[#09090b] px-3 py-1.5 text-xs text-zinc-100 focus:border-emerald-500 focus:outline-none"
            />
            <button
              type="submit"
              className="rounded border border-emerald-500/50 bg-emerald-500/15 px-3 py-1.5 font-mono text-xs text-emerald-200 hover:bg-emerald-500/25"
            >
              Ask
            </button>
          </form>
        </div>

        <div className="rounded border border-[#23232a] bg-[#0f0f12] p-4">
          <div className="text-xs font-medium uppercase tracking-wider text-zinc-400">
            Token Spend
          </div>
          <div className="mt-2 font-mono text-xl font-semibold tabular-nums text-zinc-100">
            ${(spend?.total_usd ?? 0).toFixed(4)}
          </div>
          <div className="font-mono text-[10px] text-zinc-500">
            Daily cap: ${(spend?.daily_budget_usd ?? 5).toFixed(2)}
          </div>
          <div className="mt-3 space-y-1.5 border-t border-[#23232a] pt-3 font-mono text-xs">
            {spend && Object.keys(spend.spend_by_provider).length > 0 ? (
              Object.entries(spend.spend_by_provider).map(([prov, usd]) => (
                <div key={prov} className="flex justify-between">
                  <span className="text-zinc-400">{prov}</span>
                  <span className="tabular-nums text-zinc-200">${usd.toFixed(4)}</span>
                </div>
              ))
            ) : (
              <div className="text-zinc-500">No LLM spend recorded yet.</div>
            )}
          </div>
        </div>
      </div>

      <div className="rounded border border-[#23232a] bg-[#0f0f12]">
        <div className="border-b border-[#23232a] px-4 py-2.5 text-xs font-medium uppercase tracking-wider text-zinc-400">
          Analyst Output Feed
        </div>
        <div className="divide-y divide-[#23232a] font-mono text-xs">
          {outputs.length === 0 ? (
            <div className="p-4 text-zinc-500">No analyst outputs logged yet.</div>
          ) : (
            outputs.map((ev, i) => (
              <div key={`${ev.timestamp}-${i}`} className="flex items-start justify-between gap-4 p-4">
                <div>
                  <div className="text-zinc-200">{ev.action}</div>
                  <div className="mt-1 text-[11px] text-zinc-400">
                    {JSON.stringify(ev.payload)}
                  </div>
                </div>
                <div className="shrink-0 text-[10px] text-zinc-500">{ev.timestamp}</div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
