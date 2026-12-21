"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Activity,
  Bot,
  CandlestickChart,
  ChevronLeft,
  ChevronRight,
  FlaskConical,
  Layers,
  LayoutGrid,
  ScrollText,
  Settings,
} from "lucide-react";
import { cn } from "@/lib/format";

export const NAV_ITEMS = [
  { href: "/", label: "Overview", shortLabel: "Overview", icon: LayoutGrid },
  { href: "/chart", label: "Chart", shortLabel: "Chart", icon: CandlestickChart },
  { href: "/spaces", label: "Spaces", shortLabel: "Spaces", icon: Layers },
  { href: "/backtests", label: "Backtests", shortLabel: "Backtests", icon: FlaskConical },
  { href: "/strategies", label: "Strategies", shortLabel: "Strategies", icon: Activity },
  { href: "/ai", label: "AI Analysts", shortLabel: "AI", icon: Bot },
  { href: "/orders", label: "Orders & Audit", shortLabel: "Orders", icon: ScrollText },
  { href: "/settings", label: "Settings", shortLabel: "Settings", icon: Settings },
] as const;

const STORAGE_KEY = "helix.sidebar.expanded";

export function Sidebar() {
  const pathname = usePathname();
  const [expanded, setExpanded] = useState(false);

  useEffect(() => {
    try {
      setExpanded(window.localStorage.getItem(STORAGE_KEY) === "1");
    } catch {
      // ignore storage restrictions
    }
  }, []);

  function toggleExpanded() {
    setExpanded((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem(STORAGE_KEY, next ? "1" : "0");
      } catch {
        // ignore storage restrictions
      }
      return next;
    });
  }

  return (
    <aside
      className={cn(
        "flex shrink-0 flex-col border-r border-[#2A2E39] bg-[#131722]",
        expanded ? "w-48" : "w-12"
      )}
    >
      <nav
        className="flex flex-1 flex-col gap-0.5 py-2"
        aria-label="Primary navigation"
      >
        {NAV_ITEMS.map((item) => {
          const isActive =
            item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              title={expanded ? undefined : item.label}
              aria-label={item.label}
              aria-current={isActive ? "page" : undefined}
              className={cn(
                "hx-row relative flex h-9 items-center gap-2.5 px-3 text-[12px] font-medium",
                isActive
                  ? "bg-[#1E222D] text-[#F0F3FA]"
                  : "text-[#787B86] hover:bg-[#1E222D]/70 hover:text-[#D1D4DC]"
              )}
            >
              {isActive && (
                <span
                  aria-hidden="true"
                  className="absolute inset-y-1.5 left-0 w-[2px] rounded-r bg-[#2962FF]"
                />
              )}
              <Icon
                className={cn(
                  "h-[17px] w-[17px] shrink-0",
                  isActive ? "text-[#2962FF]" : "text-current"
                )}
                strokeWidth={1.6}
                aria-hidden="true"
              />
              {expanded && <span className="truncate">{item.label}</span>}
            </Link>
          );
        })}
      </nav>

      <div className="border-t border-[#2A2E39] p-1.5">
        <button
          type="button"
          onClick={toggleExpanded}
          aria-label={expanded ? "Collapse navigation rail" : "Expand navigation rail"}
          title={expanded ? "Collapse rail" : "Expand rail"}
          className={cn(
            "hx-btn flex h-8 w-full items-center rounded text-[#787B86] hover:bg-[#1E222D] hover:text-[#D1D4DC]",
            expanded ? "justify-between px-2 text-[11px]" : "justify-center"
          )}
        >
          {expanded && <span className="truncate">Collapse</span>}
          {expanded ? (
            <ChevronLeft className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
          )}
        </button>
      </div>
    </aside>
  );
}
