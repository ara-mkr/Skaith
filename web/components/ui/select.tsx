"use client";

import { Check, ChevronDown } from "lucide-react";
import { useRef } from "react";
import { cn } from "@/lib/format";
import { moveFocus, popupClass, usePopup } from "./popup";

export interface Option<T extends string> {
  id: T;
  label: string;
  disabled?: boolean;
}

/** The app's own listbox, in place of the operating system's select. */
export function Select<T extends string>({
  label,
  value,
  options,
  onChange,
  className,
}: {
  label: string;
  value: T;
  options: Option<T>[];
  onChange: (value: T) => void;
  className?: string;
}) {
  const { id, trigger, popup, open, close, onToggle } = usePopup();
  const typed = useRef({ text: "", at: 0 });
  const current = options.find((o) => o.id === value)?.label ?? "";

  function pick(option: Option<T>) {
    if (option.disabled) return;
    close();
    if (option.id !== value) onChange(option.id);
  }

  return (
    <>
      <button
        ref={trigger}
        type="button"
        popoverTarget={id}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={`${label}: ${current}`}
        onKeyDown={(e) => {
          if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
          e.preventDefault();
          popup.current?.showPopover();
        }}
        className={cn(
          "flex items-center justify-between gap-2 rounded-md border border-line-strong bg-raised px-3 text-left text-body text-ink hover:bg-overlay",
          // One height only: two height classes on one element is a coin toss.
          !/(^| )h-/.test(className ?? "") && "h-8",
          className,
        )}
      >
        <span className="truncate">{current}</span>
        <ChevronDown className="size-3.5 shrink-0 text-muted" aria-hidden />
      </button>
      <div
        ref={popup}
        id={id}
        popover="auto"
        role="listbox"
        aria-label={label}
        onToggle={onToggle}
        // Inside a <label>, a click would otherwise reopen the list it just closed.
        onClick={(e) => e.preventDefault()}
        onKeyDown={(e) => {
          if (moveFocus(e, typed.current)) return;
          if (e.key === "Escape") {
            e.preventDefault();
            e.stopPropagation();
            close();
          } else if (e.key === "Tab") close();
          else if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            const at = options[Number((document.activeElement as HTMLElement).dataset.index)];
            if (at) pick(at);
          }
        }}
        className={popupClass}
      >
        {options.map((o, i) => (
          <div
            key={o.id}
            role="option"
            data-item
            data-index={i}
            tabIndex={-1}
            aria-selected={o.id === value}
            aria-disabled={o.disabled || undefined}
            onClick={() => pick(o)}
            onPointerMove={(e) => e.currentTarget.focus({ preventScroll: true })}
            className="flex min-h-7 items-center gap-2 rounded px-2 whitespace-nowrap focus:bg-line-strong aria-disabled:opacity-45"
          >
            <Check className={cn("size-3.5 shrink-0", o.id !== value && "invisible")} aria-hidden />
            {o.label}
          </div>
        ))}
      </div>
    </>
  );
}
