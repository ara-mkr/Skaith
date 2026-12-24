"use client";

import { Check, ChevronDown, MoreHorizontal } from "lucide-react";
import { Fragment, useRef } from "react";
import { cn } from "@/lib/format";
import { moveFocus, popupClass, usePopup } from "./popup";

export interface MenuItem {
  label: string;
  onSelect: () => void;
  /** Destructive items go last, after a divider, and still ask before they act. */
  destructive?: boolean;
  /** For a choice that is on or off. */
  checked?: boolean;
  /** The shortcut, shown at the right. */
  hint?: string;
  /** Leave the menu open, for choices made several at a time. */
  stay?: boolean;
}

/** The rows of a menu, shared with the context menu. */
export function MenuRows({ items, close }: { items: MenuItem[]; close: () => void }) {
  const firstDestructive = items.findIndex((i) => i.destructive);
  const ticks = items.some((i) => i.checked !== undefined);
  return (
    <>
        {items.map((item, i) => (
          <Fragment key={item.label}>
            {i === firstDestructive && i > 0 && <div role="separator" className="my-1 border-t border-line-strong" />}
            <button
              type="button"
              role={item.checked === undefined ? "menuitem" : "menuitemcheckbox"}
              aria-checked={item.checked}
              data-item
              tabIndex={-1}
              onClick={() => {
                if (!item.stay) close();
                item.onSelect();
              }}
              onPointerMove={(e) => e.currentTarget.focus({ preventScroll: true })}
              className={cn("flex min-h-7 w-full items-center gap-2 rounded px-2 text-left whitespace-nowrap focus:bg-line-strong", item.destructive && "text-down")}
            >
              {ticks && <Check className={cn("size-3.5 shrink-0", !item.checked && "invisible")} aria-hidden />}
              {item.label}
              {item.hint && <kbd className="ml-auto pl-6 font-sans text-meta text-muted">{item.hint}</kbd>}
            </button>
          </Fragment>
        ))}
    </>
  );
}

/** Opens from a ⋯ button, or from a word when `text` is given. */
export function Menu({ label, items, text }: { label: string; items: MenuItem[]; text?: string }) {
  const { id, trigger, popup, open, close, onToggle } = usePopup(text ? "start" : "end");
  const typed = useRef({ text: "", at: 0 });
  if (!items.length) return null;

  return (
    <>
      <button
        ref={trigger}
        type="button"
        popoverTarget={id}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={text ? undefined : label}
        title={label}
        className={cn(
          "flex h-7 shrink-0 items-center justify-center rounded-md text-soft hover:bg-raised hover:text-ink",
          text ? "gap-1 px-2 font-medium" : "w-7 border border-line-strong",
          open && "bg-raised text-ink",
        )}
      >
        {text ? (
          <>
            {text}
            <ChevronDown className="size-3 text-muted" aria-hidden />
          </>
        ) : (
          <MoreHorizontal className="size-4" aria-hidden />
        )}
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
        <MenuRows items={items} close={close} />
      </div>
    </>
  );
}
