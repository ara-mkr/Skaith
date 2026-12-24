"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { X } from "lucide-react";
import { cn } from "@/lib/format";

export function Dialog({
  title,
  onClose,
  children,
  wide,
  still,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
  /** Opens at once, for something started from the keyboard many times a day. */
  still?: boolean;
}) {
  const ref = useRef<HTMLDialogElement | null>(null);
  const from = useRef<HTMLElement | null>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (!el.open) {
      from.current = document.activeElement as HTMLElement | null;
      el.showModal();
      // Opening puts the focus on the first control, which is Close. A dialog made for typing marks its field instead.
      el.querySelector<HTMLElement>("[data-autofocus]")?.focus();
    }
    // Removing an open dialog drops the focus, so put it back where it was, unless something else took it since.
    return () => {
      setTimeout(() => {
        if (document.activeElement === document.body && !document.querySelector("dialog[open]")) from.current?.focus({ preventScroll: true });
      });
    };
  }, []);
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onClose={onClose}
      onMouseDown={(e) => {
        if (e.target === ref.current) onClose();
      }}
      className={cn(
        !still && "dialog-in",
        "m-auto max-h-[88dvh] w-[calc(100%-2rem)] overflow-y-auto rounded-lg border border-line-strong bg-overlay p-0 text-ink shadow-[0_8px_24px_rgb(0_0_0/0.45)] backdrop:bg-black/60",
        wide ? "max-w-3xl" : "max-w-lg",
      )}
    >
      <div className="p-6">
        <div className="mb-4 flex items-start justify-between gap-4">
          <h2 className="type-wide text-section font-semibold">{title}</h2>
          <button type="button" onClick={onClose} aria-label="Close" className="-m-1 rounded p-1 text-muted hover:text-ink">
            <X className="size-5" />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
