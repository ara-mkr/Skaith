"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, CandlestickChart, Search } from "lucide-react";
import { NAV_ITEMS } from "@/components/Sidebar";
import { fetchWatchlist, type WatchlistItem } from "@/lib/api";
import { cn, fmtPrice, fmtSignedPct } from "@/lib/format";

interface CommandPaletteProps {
  onClose: () => void;
}

type PaletteEntry =
  | { kind: "route"; id: string; label: string; subtitle: string; href: string }
  | { kind: "symbol"; id: string; item: WatchlistItem; href: string };

export function CommandPalette({ onClose }: CommandPaletteProps) {
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [query, setQuery] = useState("");
  const [symbols, setSymbols] = useState<WatchlistItem[]>([]);
  const [activeIndex, setActiveIndex] = useState(0);

  useEffect(() => {
    inputRef.current?.focus();
    fetchWatchlist()
      .then((res) => setSymbols(res.items))
      .catch(() => {});
  }, []);

  const entries = useMemo<PaletteEntry[]>(() => {
    const q = query.trim().toLowerCase();
    const symbolMatches: PaletteEntry[] = symbols
      .filter(
        (s) =>
          !q ||
          s.symbol.toLowerCase().includes(q) ||
          s.name.toLowerCase().includes(q) ||
          s.asset_class.toLowerCase().includes(q)
      )
      .slice(0, 8)
      .map((item) => ({
        kind: "symbol",
        id: `sym:${item.symbol}`,
        item,
        href: `/chart?symbol=${encodeURIComponent(item.symbol)}`,
      }));

    const routeMatches: PaletteEntry[] = NAV_ITEMS.filter(
      (n) => !q || n.label.toLowerCase().includes(q) || n.href.toLowerCase().includes(q)
    ).map((n) => ({
      kind: "route",
      id: `route:${n.href}`,
      label: n.label,
      subtitle: n.href,
      href: n.href,
    }));

    return [...symbolMatches, ...routeMatches];
  }, [query, symbols]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query]);

  function selectEntry(entry: PaletteEntry | undefined) {
    if (!entry) return;
    router.push(entry.href);
    onClose();
  }

  function handleKeyDown(e: React.KeyboardEvent) {
    if (e.key === "Escape") {
      e.preventDefault();
      onClose();
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      setActiveIndex((prev) => (entries.length ? (prev + 1) % entries.length : 0));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActiveIndex((prev) =>
        entries.length ? (prev - 1 + entries.length) % entries.length : 0
      );
    } else if (e.key === "Enter") {
      e.preventDefault();
      selectEntry(entries[activeIndex]);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/60 pt-[12vh] px-4 overscroll-contain"
      role="dialog"
      aria-modal="true"
      aria-label="Symbol and command search"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      onKeyDown={handleKeyDown}
    >
      <div className="w-full max-w-lg overflow-hidden rounded-md border border-[#363A45] bg-[#1E222D]">
        <div className="flex items-center gap-2.5 border-b border-[#2A2E39] px-3.5 py-2.5">
          <Search className="h-4 w-4 shrink-0 text-[#787B86]" strokeWidth={1.6} aria-hidden="true" />
          <input
            ref={inputRef}
            type="text"
            name="command_search"
            autoComplete="off"
            spellCheck={false}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search symbol (SPY, BTC/USD) or jump to page…"
            className="min-w-0 flex-1 bg-transparent text-[13px] text-[#F0F3FA] placeholder-[#787B86] focus:outline-none"
          />
          <kbd className="rounded border border-[#363A45] bg-[#131722] px-1.5 py-0.5 font-mono text-[10px] text-[#787B86]">
            ESC
          </kbd>
        </div>

        <div className="max-h-80 overflow-y-auto py-1.5">
          {entries.length === 0 ? (
            <div className="px-4 py-6 text-center text-[12px] text-[#787B86]">
              No matching symbols or commands.
            </div>
          ) : (
            entries.map((entry, idx) => {
              const active = idx === activeIndex;
              if (entry.kind === "symbol") {
                const { item } = entry;
                const up = item.change_pct >= 0;
                return (
                  <button
                    key={entry.id}
                    type="button"
                    onMouseEnter={() => setActiveIndex(idx)}
                    onClick={() => selectEntry(entry)}
                    className={cn(
                      "flex w-full items-center justify-between gap-3 px-3.5 py-2 text-left text-[12px]",
                      active ? "bg-[#2A2E39] text-[#F0F3FA]" : "text-[#D1D4DC]"
                    )}
                  >
                    <span className="flex min-w-0 items-center gap-2.5">
                      <CandlestickChart
                        className="h-3.5 w-3.5 shrink-0 text-[#787B86]"
                        strokeWidth={1.6}
                        aria-hidden="true"
                      />
                      <span className="font-mono font-semibold text-[#F0F3FA]">
                        {item.symbol}
                      </span>
                      <span className="truncate text-[11px] text-[#787B86]">
                        {item.name}
                      </span>
                    </span>
                    <span className="flex shrink-0 items-center gap-3 font-mono text-[11px] tabular-nums">
                      <span className="text-[#D1D4DC]">{fmtPrice(item.last)}</span>
                      <span className={cn("w-14 text-right", up ? "text-[#089981]" : "text-[#F23645]")}>
                        {fmtSignedPct(item.change_pct)}
                      </span>
                    </span>
                  </button>
                );
              }
              return (
                <button
                  key={entry.id}
                  type="button"
                  onMouseEnter={() => setActiveIndex(idx)}
                  onClick={() => selectEntry(entry)}
                  className={cn(
                    "flex w-full items-center justify-between gap-3 px-3.5 py-2 text-left text-[12px]",
                    active ? "bg-[#2A2E39] text-[#F0F3FA]" : "text-[#D1D4DC]"
                  )}
                >
                  <span className="flex items-center gap-2.5">
                    <ArrowRight
                      className="h-3.5 w-3.5 shrink-0 text-[#787B86]"
                      strokeWidth={1.6}
                      aria-hidden="true"
                    />
                    <span className="font-medium">{entry.label}</span>
                  </span>
                  <span className="font-mono text-[11px] text-[#787B86]">{entry.subtitle}</span>
                </button>
              );
            })
          )}
        </div>

        <div className="flex items-center justify-between border-t border-[#2A2E39] bg-[#161A25] px-3.5 py-1.5 font-mono text-[10px] text-[#787B86]">
          <span>↑↓ navigate · Enter open</span>
          <span>Symbols use demo bars until feed configured</span>
        </div>
      </div>
    </div>
  );
}
