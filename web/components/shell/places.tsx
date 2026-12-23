import type { ReactNode } from "react";

export interface Place {
  href: string;
  label: string;
  /** The digit or sign pressed with the command key. */
  key?: string;
  /** Other addresses that belong to this place. */
  also?: RegExp;
}

export const DESK: Place = { href: "/", label: "Desk", key: "1" };
export const MAIN: Place[] = [
  DESK,
  { href: "/trade", label: "Trade" },
  { href: "/copilot", label: "Copilot", key: "2" },
  { href: "/research", label: "Research", key: "3", also: /^\/(report|search)$/ },
  { href: "/chart", label: "Chart", key: "4" },
  { href: "/activity", label: "Activity", key: "5" },
];
export const SPACES: Place = { href: "/spaces", label: "Spaces" };
export const SETTINGS: Place = { href: "/settings", label: "Settings", key: "," };
export const PLACES = [...MAIN, SPACES, SETTINGS];

export const clean = (path: string) => path.replace(/\/$/, "") || "/";
export const isAt = (path: string, place: Place) => clean(path) === place.href || !!place.also?.test(clean(path));

/** Drawn for this app on a 16px grid with square ends, and shown only where the sidebar has no room for words. */
const SHAPES: Record<string, ReactNode> = {
  "/": <path d="M2.5 2.5h11v11h-11zM2.5 9.5h11M9.5 9.5v4" />,
  "/trade": <path d="M2 5.5h11M10.5 3 13 5.5 10.5 8M14 10.5H3M5.5 8 3 10.5 5.5 13" />,
  "/copilot": <path d="M2.5 3h11v8H7l-3 2.5V11H2.5z" />,
  "/research": <path d="M3 14v-3M6.33 14V8.5M9.67 14V5.5M13 14V2" />,
  "/chart": <path d="M5 1.5v3M5 11v3.5M3 4.5h4V11H3zM11 1.5v5M11 11.5v3M9 6.5h4v5H9z" />,
  "/activity": <path d="M2 3.5h2M6.5 3.5H14M2 8h2M6.5 8H14M2 12.5h2M6.5 12.5H14" />,
  "/spaces": <path d="M2.5 2.5h4v4h-4zM9.5 2.5h4v4h-4zM2.5 9.5h4v4h-4zM9.5 9.5h4v4h-4z" />,
  "/settings": <path d="M2 5h6M12 5h2M8 3h4v4H8zM2 11h2M8 11h6M4 9h4v4H4z" />,
};

export function Glyph({ of }: { of: string }) {
  return (
    <svg viewBox="0 0 16 16" className="size-4 shrink-0" fill="none" stroke="currentColor" strokeWidth={1.5} aria-hidden>
      {SHAPES[of]}
    </svg>
  );
}
