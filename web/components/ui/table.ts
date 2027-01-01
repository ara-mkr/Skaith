"use client";

/** Table styles shared by every dense list. Rows run to the edges of their pane; the header stays while they scroll. */
export const table = {
  /** For a table among other content: cancels the pane's padding so its lines reach both edges. */
  wrap: "-mx-4 overflow-x-auto border-y border-line",
  root: "w-full text-left text-meta leading-[18px]",
  head: "text-meta text-muted select-none [&_th]:sticky [&_th]:top-0 [&_th]:z-10 [&_th]:h-7 [&_th]:bg-ground [&_th]:px-3 [&_th]:font-medium [&_th]:whitespace-nowrap [&_th]:shadow-[inset_0_-1px_0_var(--line)] [&_th:first-child]:pl-4 [&_th:last-child]:pr-4",
  row: "border-b border-line last:border-0 [&>td]:h-(--row) [&>td]:px-3 [&>td]:py-1 [&>td:first-child]:pl-4 [&>td:last-child]:pr-4",
  foot: "[&_td]:sticky [&_td]:bottom-0 [&_td]:h-(--row) [&_td]:bg-ground [&_td]:px-3 [&_td]:shadow-[inset_0_1px_0_var(--line)] [&_td:first-child]:pl-4 [&_td:last-child]:pr-4",
  selected: "bg-raised outline outline-1 -outline-offset-1 outline-line-strong",
};
