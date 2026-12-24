"use client";

/** Table styles shared by every dense list. Rows run to the edges of their pane; the header stays while they scroll. */
export const table = {
  /** For a table among other content: cancels the pane's padding so its lines reach both edges. */
  wrap: "-mx-6 overflow-x-auto border-y border-line",
  root: "type-narrow w-full text-left text-body leading-[18px]",
  head: "text-meta text-muted select-none [&_th]:sticky [&_th]:top-0 [&_th]:z-10 [&_th]:h-7 [&_th]:bg-panel [&_th]:px-3 [&_th]:font-medium [&_th]:whitespace-nowrap [&_th]:shadow-[inset_0_-1px_0_var(--line)] [&_th:first-child]:pl-6 [&_th:last-child]:pr-6",
  row: "border-b border-line last:border-0 [&>td]:h-(--row) [&>td]:px-3 [&>td]:py-1 [&>td:first-child]:pl-6 [&>td:last-child]:pr-6",
  foot: "[&_td]:sticky [&_td]:bottom-0 [&_td]:h-(--row) [&_td]:bg-panel [&_td]:px-3 [&_td]:shadow-[inset_0_1px_0_var(--line)] [&_td:first-child]:pl-6 [&_td:last-child]:pr-6",
  selected: "bg-raised outline outline-1 -outline-offset-1 outline-line-strong",
};
