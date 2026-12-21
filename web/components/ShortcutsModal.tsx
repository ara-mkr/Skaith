"use client";

import { useEffect } from "react";
import { X } from "lucide-react";

const SHORTCUT_GROUPS = [
  {
    title: "Global",
    items: [
      { keys: ["⌘", "K"], desc: "Open symbol & command palette" },
      { keys: ["?"], desc: "Toggle keyboard shortcuts" },
      { keys: ["Esc"], desc: "Close dialog or cancel active tool" },
    ],
  },
  {
    title: "Chart Terminal",
    items: [
      { keys: ["1–7"], desc: "Switch timeframe (1m, 5m, 15m, 1h, 4h, 1D, 1W)" },
      { keys: ["H"], desc: "Toggle horizontal price level tool" },
      { keys: ["M"], desc: "Toggle OHLC magnet snap" },
      { keys: ["L"], desc: "Toggle logarithmic price scale" },
      { keys: ["F"], desc: "Fit all bars to viewport" },
    ],
  },
] as const;

export function ShortcutsModal({ onClose }: { onClose: () => void }) {
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  return (
    <div
      className="hx-fade-in fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 overscroll-contain"
      role="dialog"
      aria-modal="true"
      aria-label="Keyboard Shortcuts"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="hx-dialog-in w-full max-w-md overflow-hidden rounded-md border border-[#363A45] bg-[#1E222D]">
        <div className="flex items-center justify-between border-b border-[#2A2E39] px-4 py-3">
          <h2 className="text-[13px] font-semibold text-[#F0F3FA]">Keyboard Shortcuts</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close shortcuts dialog"
            className="hx-btn rounded p-1 text-[#787B86] hover:bg-[#2A2E39] hover:text-[#F0F3FA]"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <div className="space-y-4 p-4">
          {SHORTCUT_GROUPS.map((group) => (
            <div key={group.title}>
              <div className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-[#787B86]">
                {group.title}
              </div>
              <div className="divide-y divide-[#2A2E39]/70">
                {group.items.map((item) => (
                  <div
                    key={item.desc}
                    className="flex items-center justify-between gap-4 py-2 text-[12px]"
                  >
                    <span className="text-[#D1D4DC]">{item.desc}</span>
                    <span className="flex shrink-0 items-center gap-1">
                      {item.keys.map((k) => (
                        <kbd
                          key={k}
                          className="rounded border border-[#363A45] bg-[#131722] px-1.5 py-0.5 font-mono text-[10px] text-[#F0F3FA]"
                        >
                          {k}
                        </kbd>
                      ))}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
