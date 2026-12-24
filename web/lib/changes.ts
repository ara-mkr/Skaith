/** What each version brought since the one before it, in a few plain lines. Shown once after an update, and always in Settings, About. */
export const CHANGES: Record<string, string[]> = {
  "1.2.0": [
    "A new name, Skaith, and a redesign of every screen. Your records stay where they are.",
    "Trade: buy and sell simulated money by hand, with a coach that warns you before a risky order.",
    "AI spaces put money that no strategy uses into US stocks or bonds, by one fixed rule. You can turn that off.",
    "Hide your balances while you share your screen, in the app and in your computer's own notices.",
    "Rename spaces, arrange the columns of a list, and press Space on a row for a preview.",
    "Print a report or save it as a PDF.",
  ],
};

/**
 * Whether to show the note: "show" it, "remember" the version without a word, or nothing. `used` is whether there was
 * already work in the app, which is how an update differs from a first start. Older versions remembered nothing here.
 */
export function noteFor(version: string, seen: string, used: boolean): "show" | "remember" | "none" {
  if (seen === version) return "none";
  if (!seen && !used) return "remember";
  return CHANGES[version] ? "show" : "none";
}
