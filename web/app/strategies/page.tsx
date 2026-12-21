export default function StrategiesPage() {
  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div>
        <h1 className="text-lg font-semibold tracking-tight text-zinc-50">Strategies</h1>
        <p className="mt-1 text-xs text-zinc-400">
          Pipeline status (research → validated → paper → live), parameters, and promotion gate
          checklists arrive in Phases 4 and 8–9.
        </p>
      </div>
      <div className="rounded border border-[#23232a] bg-[#0f0f12] p-6 text-xs text-zinc-500">
        No strategies registered yet.
      </div>
    </div>
  );
}
