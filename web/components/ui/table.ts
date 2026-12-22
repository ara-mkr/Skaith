"use client";

/** Table styles shared by every dense list. */
export const table = {
  wrap: "overflow-x-auto rounded-lg border border-line",
  root: "type-narrow w-full text-left text-body leading-[18px]",
  head: "border-b border-line bg-panel text-meta text-muted select-none [&_th]:px-4 [&_th]:py-2 [&_th]:font-medium [&_th]:whitespace-nowrap",
  row: "border-b border-line last:border-0 [&>td]:px-4 [&>td]:py-2.5",
};
