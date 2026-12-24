"use client";

import { Dialog } from "@/components/ui";
import { PRINTS, useMod } from "@/lib/shortcuts";
import { PLACES } from "./places";

/** Every shortcut, on one page. */
export function ShortcutSheet({ onClose }: { onClose: () => void }) {
  const mod = useMod();
  const groups: [string, [string, string][]][] = [
    [
      "Everywhere",
      [
        [`${mod}K`, "Search, or run an action"],
        [`${mod}N`, "New space, strategy or conversation"],
        [`${mod}F`, "Filter the table"],
        [`${mod}R`, "Refresh"],
        ...(PRINTS ? ([[`${mod}P`, "Print or save as PDF"]] as [string, string][]) : []),
        [`${mod}\\`, "Show or hide the sidebar"],
        [`${mod}I`, "Show or hide the details"],
        [`${mod}[  ${mod}]`, "Back and forward"],
        [`⇧${mod}.`, "Stop all trading"],
        ["?", "This list"],
      ],
    ],
    ["Go to", PLACES.filter((p) => p.key).map((p) => [`${mod}${p.key}`, p.label] as [string, string])],
    [
      "In a list",
      [
        ["J  K", "Next and previous row"],
        ["↩", "Open the row, or test the strategy"],
        ["Space", "Preview the row"],
        [`${mod}D`, "Edit a copy of the strategy"],
      ],
    ],
    [
      "Chart",
      [
        ["/", "Change symbol"],
        ["1 to 6", "Bar size"],
        ["⌥↑  ⌥↓", "Move a symbol in the watchlist"],
        ["esc", "Put the drawing tool away"],
      ],
    ],
    [
      "Copilot",
      [
        ["↩", "Send"],
        ["⇧↩", "New line"],
        ["esc", "Stop the answer"],
        ["↑", "Edit the last question"],
      ],
    ],
  ];
  return (
    <Dialog title="Keyboard shortcuts" onClose={onClose} wide>
      <div className="gap-x-10 sm:columns-2">
        {groups.map(([name, rows]) => (
          <section key={name} className="mb-5 break-inside-avoid">
            <h3 className="mb-1 font-semibold">{name}</h3>
            <dl>
              {rows.map(([keys, does]) => (
                <div key={keys + does} className="flex min-h-7 items-center justify-between gap-4 border-b border-line-strong">
                  <dt className="text-soft">{does}</dt>
                  <dd>
                    <kbd className="font-sans whitespace-pre">{keys}</kbd>
                  </dd>
                </div>
              ))}
            </dl>
          </section>
        ))}
      </div>
    </Dialog>
  );
}
