"use client";

import { MoreHorizontal } from "lucide-react";
import { Fragment, useRef } from "react";
import { cn } from "@/lib/format";
import { moveFocus, popupClass, usePopup } from "./popup";

export interface MenuItem {
  label: string;
  onSelect: () => void;
  /** Destructive items go last, after a divider, and still ask before they act. */
  destructive?: boolean;
}

export function Menu({ label, items }: { label: string; items: MenuItem[] }) {
  const { id, trigger, popup, open, close, onToggle } = usePopup("end");
  const typed = useRef({ text: "", at: 0 });
  if (!items.length) return null;
  const firstDestructive = items.findIndex((i) => i.destructive);

  return (
    <>
      <button
        ref={trigger}
        type="button"
        popoverTarget={id}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={label}
        title={label}
        className="flex size-8 items-center justify-center rounded-md border border-line-strong text-soft hover:bg-raised hover:text-ink"
      >
        <MoreHorizontal className="size-4" aria-hidden />
      </button>
      <div
        ref={popup}
        id={id}
        popover="auto"
        role="menu"
        aria-label={label}
        onToggle={onToggle}
        onKeyDown={(e) => {
          if (moveFocus(e, typed.current)) return;
          if (e.key === "Escape") {
            e.preventDefault();
            e.stopPropagation();
            close();
          } else if (e.key === "Tab") close();
        }}
        className={cn(popupClass, "min-w-48")}
      >
        {items.map((item, i) => (
          <Fragment key={item.label}>
            {i === firstDestructive && i > 0 && <div role="separator" className="my-1 border-t border-line-strong" />}
            <button
              type="button"
              role="menuitem"
              data-item
              tabIndex={-1}
              onClick={() => {
                close();
                item.onSelect();
              }}
              onPointerMove={(e) => e.currentTarget.focus({ preventScroll: true })}
              className={cn("flex min-h-7 w-full items-center rounded px-2 text-left outline-none focus:bg-raised", item.destructive && "text-down")}
            >
              {item.label}
            </button>
          </Fragment>
        ))}
      </div>
    </>
  );
}
