export default function SettingsPage() {
  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div>
        <h1 className="text-lg font-semibold tracking-tight text-zinc-50">Settings</h1>
        <p className="mt-1 text-xs text-zinc-400">
          Encrypted API key management, per-role LLM selection, broker connection tests, risk
          limits, and alerts arrive in Phase 8. Secrets are never returned to the browser.
        </p>
      </div>
      <div className="rounded border border-[#23232a] bg-[#0f0f12] p-6 text-xs text-zinc-500">
        Configure environment variables via <code className="text-zinc-300">.env</code> (copied
        from <code className="text-zinc-300">.env.example</code>) during Phase 0.
      </div>
    </div>
  );
}
