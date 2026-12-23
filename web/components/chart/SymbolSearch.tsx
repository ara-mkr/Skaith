"use client";

import { ChevronDown } from "lucide-react";
import { useId, useMemo, useState } from "react";
import { popupClass, usePopup } from "@/components/ui/popup";
import type { WatchRow } from "@/lib/api";
import { useCommand } from "@/lib/commands";
import { cn } from "@/lib/format";

/** The symbol on show. Pressing it, or `/`, looks for another by symbol or by name. */
export function SymbolSearch({ symbol, known, onPick }: { symbol: string; known: WatchRow[]; onPick: (symbol: string) => void }) {
  const { id, trigger, popup, open, close, onToggle } = usePopup();
  const list = useId();
  const [query, setQuery] = useState("");
  const [at, setAt] = useState(0);
  useCommand("symbol-search", () => popup.current?.showPopover());

  const options = useMemo(() => {
    const q = query.trim().toUpperCase();
    const found = known.filter((w) => w.symbol.includes(q) || w.name.toUpperCase().includes(q)).map((w) => ({ symbol: w.symbol, name: w.name }));
    const rank = (s: string) => (s === q ? 0 : s.startsWith(q) ? 1 : 2);
    found.sort((a, b) => rank(a.symbol) - rank(b.symbol));
    if (!/^[A-Z0-9.^=-]{1,12}(\/[A-Z]{3,4})?$/.test(q) || found.some((f) => f.symbol === q)) return found;
    // Anything else can be a symbol too. It goes first unless a known one starts the same way.
    const typed = { symbol: q, name: "Look it up" };
    return found.some((f) => f.symbol.startsWith(q)) ? [...found, typed] : [typed, ...found];
  }, [known, query]);

  const pick = (chosen?: string) => {
    if (!chosen) return;
    close();
    onPick(chosen);
  };

  return (
    <>
      <button
        ref={trigger}
        type="button"
        popoverTarget={id}
        aria-haspopup="dialog"
        aria-expanded={open}
        title="Change symbol  /"
        className={cn("flex h-7 shrink-0 items-center gap-1 rounded-md px-2 font-semibold hover:bg-raised", open && "bg-raised")}
      >
        {symbol}
        <ChevronDown className="size-3 text-muted" aria-hidden />
      </button>
      <div
        ref={popup}
        id={id}
        popover="auto"
        role="dialog"
        aria-label="Change symbol"
        onToggle={(e) => {
          if (e.newState === "open") {
            setQuery("");
            setAt(0);
          }
          onToggle(e);
        }}
        className={cn(popupClass, "w-72")}
      >
        <input
          data-item
          role="combobox"
          aria-expanded
          aria-controls={list}
          aria-activedescendant={options[at] ? `${list}-${at}` : undefined}
          aria-label="Symbol or name"
          autoComplete="off"
          autoCorrect="off"
          spellCheck={false}
          placeholder="Symbol or name"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setAt(0);
          }}
          onKeyDown={(e) => {
            const to = (next: number) => {
              setAt(next);
              document.getElementById(`${list}-${next}`)?.scrollIntoView({ block: "nearest" });
            };
            if (e.key === "ArrowDown") to(Math.max(0, Math.min(at + 1, options.length - 1)));
            else if (e.key === "ArrowUp") to(Math.max(at - 1, 0));
            else if (e.key === "Enter") pick(options[at]?.symbol);
            else return;
            e.preventDefault();
          }}
          className="mb-1 h-8 w-full rounded-md border border-line-strong bg-ground px-2 placeholder:text-muted focus:border-ink focus:outline-none"
        />
        <ul id={list} role="listbox" aria-label="Symbols">
          {options.map((o, i) => (
            <li
              key={o.symbol}
              id={`${list}-${i}`}
              role="option"
              aria-selected={i === at}
              onPointerMove={() => setAt(i)}
              onClick={() => pick(o.symbol)}
              className={cn("flex h-7 items-center gap-3 rounded px-2", i === at && "bg-line-strong")}
            >
              <span className="w-16 shrink-0 font-semibold">{o.symbol}</span>
              <span className="truncate text-muted">{o.name}</span>
            </li>
          ))}
          {!options.length && <li className="px-2 py-1 text-muted">No symbol like that</li>}
        </ul>
      </div>
    </>
  );
}
