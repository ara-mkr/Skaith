import type { Metadata } from "next";
import { Sidebar } from "@/components/Sidebar";
import "./globals.css";

export const metadata: Metadata = {
  title: "Helix Quant",
  description:
    "Self-hosted AI quant trading system with honest backtesting, paper trading, and deterministic risk controls.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="flex h-screen overflow-hidden bg-[#09090b] text-zinc-100">
        <Sidebar />
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="flex h-12 shrink-0 items-center justify-between border-b border-[#23232a] bg-[#0f0f12] px-5">
            <div className="flex items-center gap-3">
              <span className="rounded border border-emerald-500/40 bg-emerald-500/10 px-2 py-0.5 font-mono text-[10px] font-semibold tracking-wider text-emerald-300">
                PAPER
              </span>
              <span className="text-xs text-zinc-400">
                Live execution locked until promotion gate (Phase 9)
              </span>
            </div>
            <button
              type="button"
              disabled
              title="Kill switch activates in Phase 6 (risk engine)"
              className="cursor-not-allowed rounded border border-rose-500/30 bg-rose-500/10 px-3 py-1 font-mono text-[10px] font-semibold tracking-wider text-rose-300/60"
            >
              KILL SWITCH (PHASE 6)
            </button>
          </header>
          <main className="flex-1 overflow-y-auto p-5">{children}</main>
        </div>
      </body>
    </html>
  );
}
