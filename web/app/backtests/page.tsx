export default function BacktestsPage() {
  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div>
        <h1 className="text-lg font-semibold tracking-tight text-zinc-50">Backtests</h1>
        <p className="mt-1 text-xs text-zinc-400">
          Event-driven backtest runner, walk-forward curves, DSR/PBO scorecards, and Monte Carlo
          bands arrive in Phases 2–3 and 8.
        </p>
      </div>
      <div className="rounded border border-[#23232a] bg-[#0f0f12] p-6 text-xs text-zinc-500">
        No backtest runs yet.
      </div>
    </div>
  );
}
