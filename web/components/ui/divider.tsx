"use client";

import { useRef } from "react";
import { cn } from "@/lib/format";

/** The line between two panes: 1px to look at, 6px to grab. Drag it, use the arrow keys, or double-click to reset. */
export function Divider({
  label,
  axis,
  size,
  min,
  max,
  onSize,
  onReset,
  before,
}: {
  label: string;
  /** "x" moves left and right, "y" up and down. */
  axis: "x" | "y";
  size: number;
  min: number;
  max: number;
  onSize: (size: number) => void;
  onReset: () => void;
  /** The pane being sized comes before the line, not after it. */
  before?: boolean;
}) {
  const way = before ? -1 : 1;
  const from = useRef<{ at: number; size: number } | null>(null);
  const set = (value: number) => onSize(Math.round(Math.min(max, Math.max(min, value))));
  return (
    <div
      role="separator"
      aria-label={label}
      aria-orientation={axis === "x" ? "vertical" : "horizontal"}
      aria-valuenow={size}
      aria-valuemin={min}
      aria-valuemax={max}
      tabIndex={0}
      onPointerDown={(e) => {
        if (e.button) return;
        e.preventDefault();
        e.currentTarget.setPointerCapture(e.pointerId);
        // What is on screen can be smaller than what was asked for, in a small window.
        const pane = (before ? e.currentTarget.previousElementSibling : e.currentTarget.nextElementSibling)?.getBoundingClientRect();
        from.current = { at: axis === "x" ? e.clientX : e.clientY, size: (axis === "x" ? pane?.width : pane?.height) ?? size };
      }}
      onPointerMove={(e) => {
        if (from.current) set(from.current.size + way * (from.current.at - (axis === "x" ? e.clientX : e.clientY)));
      }}
      onPointerUp={() => {
        from.current = null;
      }}
      onPointerCancel={() => {
        from.current = null;
      }}
      onDoubleClick={onReset}
      onKeyDown={(e) => {
        const grow = axis === "x" ? "ArrowLeft" : "ArrowUp";
        const shrink = axis === "x" ? "ArrowRight" : "ArrowDown";
        const step = e.shiftKey ? 80 : 16;
        if (e.key === grow) set(size + way * step);
        else if (e.key === shrink) set(size - way * step);
        else return;
        e.preventDefault();
        e.stopPropagation();
      }}
      className={cn(
        "relative z-20 shrink-0 bg-line hover:bg-line-strong active:bg-muted",
        "after:absolute after:content-['']",
        axis === "x" ? "w-px cursor-col-resize after:inset-y-0 after:-left-[3px] after:w-1.5" : "h-px cursor-row-resize after:inset-x-0 after:-top-[3px] after:h-1.5",
      )}
    />
  );
}
