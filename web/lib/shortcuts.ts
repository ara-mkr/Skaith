"use client";

import { useSyncExternalStore } from "react";
import { PLACES } from "@/components/shell/places";

const mac = typeof navigator !== "undefined" && /mac/i.test(navigator.userAgent);

/** Whether this window can print. The Linux app's cannot. */
export const PRINTS = typeof navigator !== "undefined" && !/QtWebEngine/.test(navigator.userAgent);

const never = () => () => {};

/** How the command key is written on this computer. The page is built ahead of time, so it starts as the Mac's. */
export function useMod(): string {
  return useSyncExternalStore(never, () => (mac ? "⌘" : "Ctrl "), () => "⌘");
}

export function typing(target: EventTarget | null): boolean {
  return target instanceof HTMLElement && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName));
}

/** The command a key press stands for, or "". On a Mac the command key, elsewhere control. */
export function shortcut(e: KeyboardEvent): string {
  if (!(mac ? e.metaKey && !e.ctrlKey : e.ctrlKey && !e.metaKey) || e.altKey) return "";
  // With shift held the key reads as ">" on many layouts, so the physical key decides.
  if (e.shiftKey) return e.code === "Period" ? "stop" : "";
  const place = PLACES.find((p) => p.key === e.key);
  if (place) return `go:${place.href}`;
  return { k: "palette", n: "new", p: "print", f: "find", r: "refresh", i: "inspector", d: "duplicate", "\\": "sidebar", "[": "back", "]": "forward" }[e.key.toLowerCase()] ?? "";
}

/** J and K, and the arrows once a row has focus, move through the rows on show. Enter opens the focused one. */
export function moveRow(e: KeyboardEvent): boolean {
  if (e.metaKey || e.ctrlKey || e.altKey || typing(e.target) || document.querySelector("[popover]:popover-open")) return false;
  const rows = [...document.querySelectorAll<HTMLElement>("main tbody tr, main [data-row]")]
    .map((row) => (row.matches("a, button") ? row : row.querySelector<HTMLElement>("a, button")))
    .filter((el): el is HTMLElement => !!el && el.offsetParent !== null);
  const at = rows.indexOf(document.activeElement as HTMLElement);
  const step = { j: 1, k: -1, ArrowDown: at < 0 ? 0 : 1, ArrowUp: at < 0 ? 0 : -1 }[e.key];
  if (!step || !rows.length) return false;
  const next = rows[Math.min(rows.length - 1, Math.max(0, at + step))];
  next.focus();
  next.scrollIntoView({ block: "nearest" });
  return true;
}
