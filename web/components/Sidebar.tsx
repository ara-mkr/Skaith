"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  Bot,
  CandlestickChart,
  FlaskConical,
  LayoutDashboard,
  ListChecks,
  Settings,
} from "lucide-react";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/chart", label: "Chart", icon: CandlestickChart },
  { href: "/backtests", label: "Backtests", icon: FlaskConical },
  { href: "/strategies", label: "Strategies", icon: Activity },
  { href: "/ai", label: "AI Analysts", icon: Bot },
  { href: "/orders", label: "Orders & Audit", icon: ListChecks },
  { href: "/settings", label: "Settings", icon: Settings },
] as const;

export function Sidebar() {
  const pathname = usePathname();

  return (
    <aside className="flex w-52 shrink-0 flex-col border-r border-[#23232a] bg-[#0f0f12]">
      <div className="flex h-12 items-center gap-2 border-b border-[#23232a] px-4">
        <div className="flex h-6 w-6 items-center justify-center rounded border border-emerald-500/40 bg-emerald-500/10 text-xs font-bold text-emerald-400">
          H
        </div>
        <div className="flex flex-col leading-none">
          <span className="text-xs font-semibold tracking-wider text-zinc-100">
            HELIX QUANT
          </span>
          <span className="text-[10px] text-zinc-500">TERMINAL</span>
        </div>
      </div>

      <nav className="flex-1 space-y-0.5 p-2" aria-label="Primary navigation">
        {NAV_ITEMS.map((item) => {
          const isActive =
            item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`flex items-center gap-2.5 rounded px-2.5 py-2 text-xs font-medium transition-colors ${
                isActive
                  ? "bg-zinc-800/90 text-zinc-50"
                  : "text-zinc-400 hover:bg-zinc-800/40 hover:text-zinc-200"
              }`}
            >
              <Icon className="h-3.5 w-3.5 shrink-0" />
              <span>{item.label}</span>
            </Link>
          );
        })}
      </nav>

      <div className="border-t border-[#23232a] p-3 text-[11px] leading-relaxed text-zinc-500">
        Honest backtests. Paper by default. LLMs never place orders.
      </div>
    </aside>
  );
}
