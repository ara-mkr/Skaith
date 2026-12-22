"use client";

import { useEffect, useState } from "react";
import { ModelPicker } from "@/components/TeamPicker";
import { useToast } from "@/components/ToastProvider";
import { Button, ErrorNote, Field, Loading, Page, Section, inputBase, inputClass } from "@/components/ui";
import { del, put, type AppSettings, type NotifyPrefs, type RiskLimits, type VoiceState } from "@/lib/api";
import { cn } from "@/lib/format";
import { useApi } from "@/lib/hooks";

type Save = (path: string, body: unknown, done: string) => Promise<boolean>;

function KeyRow({ name, label, hint, saved, save, passcode }: { name: string; label: string; hint?: string; saved: boolean; save: Save; passcode?: string }) {
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (v: string) => {
    setBusy(true);
    if (await save("/settings/keys", { key: name, value: v, passcode: passcode ?? "" }, v ? `${label} saved` : `${label} removed`)) setValue("");
    setBusy(false);
  };
  return (
    <form
      className="flex flex-wrap items-end gap-2 border-b border-line py-3"
      onSubmit={(e) => {
        e.preventDefault();
        void submit(value);
      }}
    >
      <div className="min-w-56 flex-1">
        <Field label={label} hint={hint}>
          <input
            type="password"
            autoComplete="off"
            spellCheck={false}
            className={inputClass}
            placeholder={saved ? "Saved. Paste a new one to replace it" : "Not set"}
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
        </Field>
      </div>
      <Button type="submit" busy={busy} disabled={!value.trim()} className={hint ? "mb-6" : ""}>
        Save
      </Button>
      {saved && (
        <Button look="quiet" onClick={() => void submit("")} disabled={busy} className={hint ? "mb-6" : ""}>
          Remove
        </Button>
      )}
    </form>
  );
}

function LimitsForm({ limits, needsPasscode, save }: { limits: RiskLimits; needsPasscode: boolean; save: Save }) {
  const [draft, setDraft] = useState(limits);
  const [passcode, setPasscode] = useState("");
  useEffect(() => setDraft(limits), [limits]);
  const fields: [keyof RiskLimits & string, string, string, number][] = [
    ["max_daily_loss_pct", "Stop buying after losing in a day (%)", "Across all spaces", 100],
    ["max_drawdown_pct", "Stop everything when down (%)", "From the highest total value", 100],
    ["max_position_pct", "Most in one symbol (%)", "Of the whole desk", 100],
    ["max_order_notional", "Largest single order ($)", "Bigger ones are refused", 1],
  ];
  const looser = fields.some(([k]) => Number(draft[k]) > Number(limits[k]));
  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        void save("/settings/risk", { limits: draft, confirm_loosen: looser, passcode }, "Limits saved").then(() => setPasscode(""));
      }}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        {fields.map(([key, label, hint, scale]) => (
          <Field key={key} label={label} hint={hint}>
            <input
              type="number"
              step="any"
              min={0.1}
              className={inputClass}
              value={Number((Number(draft[key]) * scale).toFixed(4))}
              onChange={(e) => setDraft({ ...draft, [key]: Number(e.target.value) / scale })}
            />
          </Field>
        ))}
      </div>
      {looser && (
        <div className="border-l-2 border-warn pl-3">
          <p className="mb-2">This allows bigger losses than before.</p>
          {needsPasscode && (
            <Field label="Passcode">
              <input type="password" autoComplete="off" className={cn(inputClass, "max-w-60")} value={passcode} onChange={(e) => setPasscode(e.target.value)} />
            </Field>
          )}
        </div>
      )}
      <Button type="submit" look={looser ? "danger" : "primary"}>
        {looser ? "Allow bigger losses" : "Save limits"}
      </Button>
    </form>
  );
}

function NotifyForm({ prefs, save }: { prefs: NotifyPrefs; save: Save }) {
  const [step, setStep] = useState(String(prefs.move_step * 100));
  const set = (p: Partial<NotifyPrefs>) => void save("/settings/notifications", { ...prefs, ...p }, "Notifications saved");
  const row = (label: string, checked: boolean, on: (v: boolean) => void) => (
    <label className="flex items-center gap-2.5">
      <input type="checkbox" className="size-4 accent-(--ink)" checked={checked} onChange={(e) => on(e.target.checked)} />
      {label}
    </label>
  );
  return (
    <div className="space-y-3">
      {row("When a space gains or loses money", prefs.moves, (moves) => set({ moves }))}
      {prefs.moves && (
        <div className="flex items-center gap-2 pl-6.5 text-soft">
          Each time it moves
          <input
            type="number"
            aria-label="Percent move"
            min={0.5}
            max={50}
            step={0.5}
            className={cn(inputBase, "w-20")}
            value={step}
            onChange={(e) => setStep(e.target.value)}
            onBlur={() => set({ move_step: Math.min(50, Math.max(0.5, Number(step) || 2)) / 100 })}
          />
          percent
        </div>
      )}
      {row("A summary after the market closes", prefs.daily, (daily) => set({ daily }))}
      {row("Every single trade", prefs.trades, (trades) => set({ trades }))}
      <p className="text-[13px] text-muted">You always hear when a space stops itself.</p>
    </div>
  );
}

function AssistantForm({ ai, save }: { ai: AppSettings["ai"]; save: Save }) {
  const [name, setName] = useState(ai.assistant.chosen);
  const voice = useApi<VoiceState>("/voice");
  const toast = useToast();
  useEffect(() => setName(ai.assistant.chosen), [ai.assistant.chosen]);
  return (
    <div className="space-y-4">
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          void save("/settings/assistant", { name }, name.trim() ? "Name saved" : "The name follows the model again");
        }}
      >
        <div className="w-60">
          <Field label="Name">
            <input className={inputClass} maxLength={24} placeholder={ai.assistant.name} value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
        </div>
        <Button type="submit" disabled={name.trim() === ai.assistant.chosen}>
          Save
        </Button>
        {ai.assistant.chosen && (
          <Button look="quiet" onClick={() => void save("/settings/assistant", { name: "" }, "The name follows the model again")}>
            Use the model&apos;s name
          </Button>
        )}
      </form>
      {voice.data?.possible && voice.data.status === "ready" && (
        <p className="text-soft">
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
    </div>
  );
}

export default function SettingsPage() {
  const toast = useToast();
  const { data, error, reload } = useApi<AppSettings>("/settings");
  const [problem, setProblem] = useState("");
  const [passcode, setPasscode] = useState({ current: "", next: "" });
  const [livePass, setLivePass] = useState("");

  const save: Save = async (path, body, done) => {
    setProblem("");
    try {
      await put(path, body);
      await reload();
      toast("good", done);
      return true;
    } catch (e) {
      const text = e instanceof Error ? e.message : "Could not save";
      setProblem(text);
      toast("bad", "Not saved", text);
      return false;
    }
  };
  if (!data) return <Page title="Settings">{error ? <ErrorNote retry={reload}>{error}</ErrorNote> : <Loading />}</Page>;
  const keys = data.encrypted_keys;
  const current = data.ai.preference;

  return (
    <Page title="Settings">
      <ErrorNote>{problem}</ErrorNote>
      <div className="max-w-2xl">
        <Section title="AI model" className="mt-0" note={`In use now: ${data.ai.active.provider === "builtin" ? "the built-in assistant" : data.ai.active.model}.`}>
          <div className="space-y-4">
            <ModelPicker
              label="Lead model"
              ai={data.ai}
              value={current.provider === "auto" ? null : { provider: current.provider, model: current.model }}
              empty="Best one connected"
              extra={[{ id: "builtin", label: "Built-in assistant only" }]}
              onChange={(v) => void save("/settings/ai", { provider: v?.provider ?? "auto", model: v?.model ?? "", partner: current.partner }, "Model changed")}
            />
            <ModelPicker
              label="Connect a second model"
              ai={data.ai}
              value={current.partner}
              empty="None"
              onChange={(partner) => void save("/settings/ai", { provider: current.provider, model: current.model, partner }, partner ? "Models connected" : "Using one model")}
            />
            <p className="text-[13px] text-muted">
              With two, both answer every question on their own and the lead merges the answers. It takes about twice as long and uses both.
            </p>
          </div>

          <h3 className="mt-6 font-semibold">Subscriptions</h3>
          <ul className="mt-1">
            {data.ai.providers
              .filter((p) => p.kind === "plan")
              .map((p) => (
                <li key={p.id} className="flex flex-wrap items-baseline justify-between gap-x-6 border-b border-line py-3">
                  <span>{p.label}</span>
                  <span className={cn("text-[13.5px]", p.ready ? "text-up" : "text-muted")}>
                    {p.ready ? "Connected" : p.installed ? `Signed out. ${p.help}` : `Install ${p.id === "claude_plan" ? "Claude Code" : "Codex"} to use it`}
                  </span>
                </li>
              ))}
          </ul>
          <p className="mt-2 text-[13px] text-muted">
            Uses the company&apos;s own app on this computer, with your sign-in. It counts towards your plan&apos;s limits. Google does not allow this for
            Gemini, so Gemini needs a key.
          </p>

          <h3 className="mt-6 font-semibold">Keys</h3>
          <div>
            <KeyRow name="OPENROUTER_API_KEY" label="OpenRouter API key" hint="One key for hundreds of models from every large vendor." saved={!!keys.OPENROUTER_API_KEY} save={save} />
            <KeyRow name="ANTHROPIC_API_KEY" label="Claude API key" saved={!!keys.ANTHROPIC_API_KEY} save={save} />
            <KeyRow name="OPENAI_API_KEY" label="OpenAI API key" saved={!!keys.OPENAI_API_KEY} save={save} />
            <KeyRow name="GEMINI_API_KEY" label="Gemini API key" saved={!!keys.GEMINI_API_KEY} save={save} />
          </div>
          <p className="mt-2 text-[13px] text-muted">
            Keys are encrypted on this computer and never shown again. Hosted models stop at ${data.ai.daily_budget_usd.toFixed(2)} a day. A
            model running on this computer is free.
          </p>
        </Section>

        <Section title="Your coach" note={`On the Trade page you call it with "Hey ${data.ai.assistant.name}". Left empty, the name follows the model you use.`}>
          <AssistantForm ai={data.ai} save={save} />
        </Section>

        <Section title="Notifications">
          <NotifyForm prefs={data.notify} save={save} />
        </Section>

        <Section title="Desk limits" note="These apply to all spaces together, on top of each space's own loss limit.">
          <LimitsForm limits={data.risk_limits} needsPasscode={data.passcode_set} save={save} />
        </Section>

        <Section title="Passcode" note="Needed to trade real money, to save real-money keys and to loosen limits. Five wrong tries lock it for 15 minutes.">
          <form
            className="flex flex-wrap items-end gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              void save("/settings/passcode", { new: passcode.next, current: passcode.current }, "Passcode saved").then((ok) => ok && setPasscode({ current: "", next: "" }));
            }}
          >
            {data.passcode_set && (
              <Field label="Current">
                <input type="password" autoComplete="off" className={inputClass} value={passcode.current} onChange={(e) => setPasscode({ ...passcode, current: e.target.value })} />
              </Field>
            )}
            <Field label={data.passcode_set ? "New" : "Choose a passcode"}>
              <input type="password" autoComplete="new-password" minLength={8} className={inputClass} placeholder="At least 8 characters" value={passcode.next} onChange={(e) => setPasscode({ ...passcode, next: e.target.value })} />
            </Field>
            <Button type="submit" disabled={passcode.next.length < 8}>
              {data.passcode_set ? "Change passcode" : "Set passcode"}
            </Button>
          </form>
        </Section>

        <Section
          title="Broker"
          note="Connect your own Alpaca account. Make the keys at alpaca.markets and never enter bank or card details here. Your money stays at the broker."
        >
          <KeyRow name="ALPACA_API_KEY" label="Paper key" saved={!!keys.ALPACA_API_KEY} save={save} />
          <KeyRow name="ALPACA_SECRET_KEY" label="Paper secret" saved={!!keys.ALPACA_SECRET_KEY} save={save} />
          <h3 className="mt-6 font-semibold">Real money</h3>
          <p className="text-[13.5px] text-muted">
            {data.mode === "live" ? "Real-money mode is on." : "Real-money mode is off. Turn it on by setting HELIX_MODE=live in the settings file and restarting."}{" "}
            Even then, a space needs to pass every check and 30 days of paper trading.
          </p>
          {data.passcode_set ? (
            <>
              <div className="mt-3 max-w-60">
                <Field label="Passcode">
                  <input type="password" autoComplete="off" className={inputClass} value={livePass} onChange={(e) => setLivePass(e.target.value)} />
                </Field>
              </div>
              <KeyRow name="ALPACA_LIVE_API_KEY" label="Real-money key" saved={!!keys.ALPACA_LIVE_API_KEY} save={save} passcode={livePass} />
              <KeyRow name="ALPACA_LIVE_SECRET_KEY" label="Real-money secret" saved={!!keys.ALPACA_LIVE_SECRET_KEY} save={save} passcode={livePass} />
            </>
          ) : (
            <p className="mt-2 text-soft">Set a passcode above to add real-money keys.</p>
          )}
        </Section>

        <Section title="On this computer">
          <p className="text-soft">
            {data.price_files} price histories and all your records are kept in <span className="break-all text-ink">{data.data_dir}</span>.
          </p>
        </Section>
      </div>
    </Page>
  );
}
