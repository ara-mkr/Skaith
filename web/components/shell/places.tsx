export interface Place {
  href: string;
  label: string;
  /** The digit or sign pressed with the command key. */
  key?: string;
  /** Other addresses that belong to this place. */
  also?: RegExp;
}

export const DESK: Place = { href: "/", label: "Desk", key: "1", also: /^\/chart$/ };
export const MAIN: Place[] = [
  DESK,
  { href: "/trade", label: "Trade" },
  { href: "/copilot", label: "Skaithbot", key: "2" },
  { href: "/research", label: "Research", key: "3", also: /^\/(report|search)$/ },
  { href: "/chart", label: "Chart", key: "4" },
  { href: "/activity", label: "Activity", key: "5" },
];
export const SPACES: Place = { href: "/spaces", label: "Spaces", also: /^\/(space|ai-space)$/ };
export const SETTINGS: Place = { href: "/settings", label: "Settings", key: "," };
export const PLACES = [...MAIN, SPACES, SETTINGS];
/** What the top bar shows. The chart is the desk, so it has no name of its own there, and Skaithbot has a button. */
export const NAV = [DESK, SPACES, ...MAIN.slice(1).filter((p) => p.href !== "/chart" && p.href !== "/copilot")];

export const clean = (path: string) => path.replace(/\/$/, "") || "/";
export const isAt = (path: string, place: Place) => clean(path) === place.href || !!place.also?.test(clean(path));
