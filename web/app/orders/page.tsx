export default function OrdersPage() {
  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div>
        <h1 className="text-lg font-semibold tracking-tight text-zinc-50">Orders &amp; Audit</h1>
        <p className="mt-1 text-xs text-zinc-400">
          Full decision trail (signal → sizing → risk checks → broker reply) arrives in Phases
          6–8.
        </p>
      </div>
      <div className="rounded border border-[#23232a] bg-[#0f0f12] p-6 text-xs text-zinc-500">
        Audit log is empty.
      </div>
    </div>
  );
}
