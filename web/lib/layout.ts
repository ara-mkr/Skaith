"use client";

import { useCallback, useSyncExternalStore } from "react";

/** Choices about the window (pane sizes, what is open) that are remembered between launches. */
type Value = string | number | boolean;
const KEY = "skaith.layout";
const listeners = new Set<() => void>();
let saved: Record<string, Value> | null = null;
let timer: ReturnType<typeof setTimeout> | undefined;

function all(): Record<string, Value> {
  if (saved) return saved;
  try {
    saved = JSON.parse(localStorage.getItem(KEY) ?? "{}") as Record<string, Value>;
  } catch {
    saved = {};
  }
  return saved;
}

function write(name: string, value: Value) {
  saved = { ...all(), [name]: value };
  listeners.forEach((tell) => tell());
  // Dragging a divider changes the value many times a second; one write at the end is enough.
  clearTimeout(timer);
  timer = setTimeout(() => {
    try {
      localStorage.setItem(KEY, JSON.stringify(saved));
    } catch {
      // A full or blocked store only means the layout is not remembered.
    }
  }, 150);
}

function subscribe(tell: () => void) {
  listeners.add(tell);
  return () => void listeners.delete(tell);
}

export function useLayout<T extends Value>(name: string, initial: T): [T, (value: T) => void] {
  const value = useSyncExternalStore(
    subscribe,
    () => {
      const found = all()[name];
      return (typeof found === typeof initial ? found : initial) as T;
    },
    () => initial,
  );
  return [value, useCallback((next: T) => write(name, next), [name])];
}

/** Whether the window is at least this many pixels wide. */
export function useWide(px: number): boolean {
  const query = `(min-width: ${px}px)`;
  return useSyncExternalStore(
    useCallback(
      (tell) => {
        const media = window.matchMedia(query);
        media.addEventListener("change", tell);
        return () => media.removeEventListener("change", tell);
      },
      [query],
    ),
    () => window.matchMedia(query).matches,
    () => true,
  );
}
